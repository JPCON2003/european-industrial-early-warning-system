#!/usr/bin/env Rscript
# Rownolegla estymacja modeli regresji logistycznej (Model A, Model B Core, Model B Full)
# na tych samych zbiorach CSV co w Pythonie (data/processed/panel_nowcast_h0.csv i panel_forecast_h1.csv).
# Wymagane pakiety (opcjonalnie dla dodatkowych testow): pROC, PRROC, car, lmtest, sandwich.
# Uruchomienie: Rscript R/logistic_models.R

suppressPackageStartupMessages({
  has_proc     <- requireNamespace("pROC", quietly = TRUE)
  has_prroc    <- requireNamespace("PRROC", quietly = TRUE)
  has_car      <- requireNamespace("car", quietly = TRUE)
  has_lmtest   <- requireNamespace("lmtest", quietly = TRUE)
  has_sandwich <- requireNamespace("sandwich", quietly = TRUE)
})

# Funkcje pomocnicze (zgodne z implementacja w Pythonie)

sigmoid <- function(z) {
  1 / (1 + exp(-pmax(pmin(z, 35), -35)))
}

logit_fn <- function(p) {
  pc <- pmax(pmin(p, 1 - 1e-6), 1e-6)
  log(pc / (1 - pc))
}

standardize_from_train <- function(train_df, target_df, cols, clip_z = 6.0) {
  out <- target_df
  for (col in cols) {
    mu <- mean(train_df[[col]])
    sd_val <- sqrt(mean((train_df[[col]] - mu)^2))  # population SD matching NumPy ddof=0
    if (sd_val < 1e-12) sd_val <- 1.0
    z <- (target_df[[col]] - mu) / sd_val
    out[[col]] <- pmax(pmin(z, clip_z), -clip_z)
  }
  out
}

roc_auc_manual <- function(y_true, y_score) {
  r <- rank(y_score, ties.method = "average")
  n1 <- sum(y_true == 1)
  n0 <- sum(y_true == 0)
  (sum(r[y_true == 1]) - n1 * (n1 + 1) / 2) / (n1 * n0)
}

compute_metrics <- function(y_true, y_prob, threshold = 0.50) {
  p <- pmax(pmin(y_prob, 1 - 1e-15), 1e-15)
  pred <- as.integer(p >= threshold)
  tp <- sum(pred == 1 & y_true == 1)
  tn <- sum(pred == 0 & y_true == 0)
  fp <- sum(pred == 1 & y_true == 0)
  fn <- sum(pred == 0 & y_true == 1)
  n  <- length(y_true)

  acc  <- (tp + tn) / n
  prec <- ifelse(tp + fp > 0, tp / (tp + fp), 0)
  rec  <- ifelse(tp + fn > 0, tp / (tp + fn), 0)
  spec <- ifelse(tn + fp > 0, tn / (tn + fp), 0)
  f1   <- ifelse(prec + rec > 0, 2 * prec * rec / (prec + rec), 0)

  auc <- if (has_proc) as.numeric(pROC::auc(y_true, p, quiet = TRUE)) else roc_auc_manual(y_true, p)
  prauc <- if (has_prroc) {
    PRROC::pr.curve(scores.class0 = p[y_true == 1], scores.class1 = p[y_true == 0])$auc.integral
  } else {
    NA_real_
  }
  logloss <- -mean(y_true * log(p) + (1 - y_true) * log(1 - p))
  brier   <- mean((p - y_true)^2)

  # 10-bin Expected Calibration Error (ECE in pp)
  bins <- cut(p, breaks = seq(0, 1, by = 0.1), include.lowest = TRUE, right = FALSE)
  ece <- 0
  for (lv in levels(bins)) {
    idx <- which(bins == lv)
    if (length(idx) > 0) {
      ece <- ece + (length(idx) / n) * abs(mean(p[idx]) - mean(y_true[idx]))
    }
  }

  data.frame(
    n_obs = n,
    accuracy_pct = round(100 * acc, 2),
    precision_pct = round(100 * prec, 2),
    recall_pct = round(100 * rec, 2),
    specificity_pct = round(100 * spec, 2),
    f1_pct = round(100 * f1, 2),
    roc_auc = round(auc, 4),
    pr_auc = round(prauc, 4),
    log_loss = round(logloss, 4),
    brier_score = round(brier, 4),
    ece_pp = round(100 * ece, 2),
    tp = tp, fp = fp, tn = tn, fn = fn,
    stringsAsFactors = FALSE
  )
}

fit_platt_calibrator <- function(p_val, y_val) {
  cal_df <- data.frame(y = y_val, z = logit_fn(p_val))
  glm(y ~ z, data = cal_df, family = binomial(link = "logit"))
}

apply_platt_calibrator <- function(cal_mod, p_raw) {
  as.numeric(predict(cal_mod, newdata = data.frame(z = logit_fn(p_raw)), type = "response"))
}

# Glowna funkcja estymacji dla wybranego horyzontu

run_horizon_r <- function(horizon_label, csv_path) {
  cat(sprintf("\nRunning R logistic models for %s\n", horizon_label))
  df <- read.csv(csv_path, stringsAsFactors = FALSE)

  # Fixed factor ordering matching Python FeatureEncoder reference levels
  countries_order <- c("AT","BE","BG","CZ","DK","FI","FR","EL","ES",
                       "NL","LT","DE","PL","PT","RO","SE","HU","IT")
  sectors_order <- paste0("C", 10:33)
  df$country <- factor(df$country, levels = countries_order)
  df$sector  <- factor(df$sector,  levels = sectors_order)
  df$month   <- factor(df$month,   levels = 1:12)

  tr_raw <- df[df$split == "train", ]
  va_raw <- df[df$split == "val", ]
  te_raw <- df[df$split == "test", ]

  num_a <- c("ipi_carryover_pct", "ipi_trend_3m_6m_pct", "ipi_mom", "ipi_yoy", "ipi_cv_6m_pct")
  num_b_core <- c(num_a, "ppi_yoy", "industry_confidence")
  num_b_full <- c(num_a, "ppi_yoy", "ppi_mom", "industry_confidence_change",
                  "production_expectations", "order_books")

  all_num <- unique(c(num_b_core, num_b_full))
  tr <- standardize_from_train(tr_raw, tr_raw, all_num, clip_z = 6.0)
  va <- standardize_from_train(tr_raw, va_raw, all_num, clip_z = 6.0)
  te <- standardize_from_train(tr_raw, te_raw, all_num, clip_z = 6.0)

  f_a      <- as.formula(paste("y_decline_yoy ~", paste(c(num_a, "country", "sector", "month"), collapse = " + ")))
  f_b_core <- as.formula(paste("y_decline_yoy ~", paste(c(num_b_core, "country", "sector", "month"), collapse = " + ")))
  f_b_full <- as.formula(paste("y_decline_yoy ~", paste(c(num_b_full, "country", "sector", "month"), collapse = " + ")))

  mod_a      <- glm(f_a,      data = tr, family = binomial(link = "logit"))
  mod_b_core <- glm(f_b_core, data = tr, family = binomial(link = "logit"))
  mod_b_full <- glm(f_b_full, data = tr, family = binomial(link = "logit"))

  # Likelihood Ratio Test (nested Model A vs Model B Full)
  lrt <- anova(mod_a, mod_b_full, test = "Chisq")
  cat(sprintf("LRT Model B Full vs Model A: Deviance = %.2f, df = %d, p = %.3e\n",
              lrt$Deviance[2], lrt$Df[2], lrt$`Pr(>Chi)`[2]))

  # Predict + Platt calibrate strictly on Validation (2023-2024)
  models <- list(Model_A = mod_a, Model_B_Core = mod_b_core, Model_B_Full = mod_b_full)
  res_list <- list()
  te_probs_cal <- list()

  for (m_name in names(models)) {
    mod <- models[[m_name]]
    p_va_raw <- as.numeric(predict(mod, newdata = va, type = "response"))
    p_te_raw <- as.numeric(predict(mod, newdata = te, type = "response"))
    cal_mod  <- fit_platt_calibrator(p_va_raw, va$y_decline_yoy)
    p_te_cal <- apply_platt_calibrator(cal_mod, p_te_raw)
    te_probs_cal[[m_name]] <- p_te_cal

    r_raw <- cbind(horizon = horizon_label, model = m_name, calibrated = FALSE,
                   compute_metrics(te$y_decline_yoy, p_te_raw))
    r_cal <- cbind(horizon = horizon_label, model = m_name, calibrated = TRUE,
                   compute_metrics(te$y_decline_yoy, p_te_cal))
    res_list[[length(res_list) + 1]] <- r_raw
    res_list[[length(res_list) + 1]] <- r_cal
  }

  # DeLong test for ROC-AUC difference on test split (2025+)
  if (has_proc) {
    roc_a <- pROC::roc(te$y_decline_yoy, te_probs_cal$Model_A, quiet = TRUE)
    roc_b <- pROC::roc(te$y_decline_yoy, te_probs_cal$Model_B_Full, quiet = TRUE)
    dl <- pROC::roc.test(roc_a, roc_b, method = "delong", paired = TRUE)
    cat(sprintf("DeLong paired ROC-AUC test (test 2025+): AUC_A=%.4f, AUC_B=%.4f, Z=%.2f, p=%.4f\n",
                as.numeric(roc_a$auc), as.numeric(roc_b$auc), dl$statistic, dl$p.value))
  }

  # Coefficients, Odds Ratios & optional month-clustered SEs for Model B Full
  sm <- summary(mod_b_full)$coefficients
  keep_vars <- c("(Intercept)", num_b_full)
  coef_tbl <- data.frame(
    horizon = horizon_label,
    model = "Model_B_Full",
    variable = keep_vars,
    beta_std = round(sm[keep_vars, "Estimate"], 4),
    se_std = round(sm[keep_vars, "Std. Error"], 4),
    z_stat = round(sm[keep_vars, "z value"], 2),
    p_value = sm[keep_vars, "Pr(>|z|)"],
    odds_ratio_1sd = round(exp(sm[keep_vars, "Estimate"]), 4),
    or_ci95_lo = round(exp(sm[keep_vars, "Estimate"] - 1.96 * sm[keep_vars, "Std. Error"]), 4),
    or_ci95_hi = round(exp(sm[keep_vars, "Estimate"] + 1.96 * sm[keep_vars, "Std. Error"]), 4),
    stringsAsFactors = FALSE
  )

  if (has_sandwich && has_lmtest) {
    vc_cl <- sandwich::vcovCL(mod_b_full, cluster = tr$date)
    ct_cl <- lmtest::coeftest(mod_b_full, vcov = vc_cl)
    coef_tbl$se_clustered_month <- round(ct_cl[keep_vars, "Std. Error"], 4)
    coef_tbl$p_clustered_month  <- ct_cl[keep_vars, "Pr(>|z|)"]
  }

  if (has_car) {
    # Continuous-only VIF (exact match to Python VIF table)
    vif_vals <- car::vif(lm(as.formula(paste("y_decline_yoy ~", paste(num_b_full, collapse = " + "))), data = tr))
    coef_tbl$vif_train <- c(NA_real_, round(as.numeric(vif_vals[num_b_full]), 2))
  }

  list(metrics = do.call(rbind, res_list), coefs = coef_tbl)
}

# Uruchomienie dla obu horyzontow i zapis wynikow

res_h0 <- run_horizon_r("nowcast_h0",  "data/processed/panel_nowcast_h0.csv")
res_h1 <- run_horizon_r("forecast_h1", "data/processed/panel_forecast_h1.csv")

metrics_all <- rbind(res_h0$metrics, res_h1$metrics)
coefs_all   <- rbind(res_h0$coefs,   res_h1$coefs)

write.csv(metrics_all, "reports/r_model_comparison.csv", row.names = FALSE)
write.csv(coefs_all,   "reports/r_coefficients_odds_ratios.csv", row.names = FALSE)

cat("\nR evaluation summary (test 2025+, calibrated):\n")
print(metrics_all[metrics_all$calibrated == TRUE,
                  c("horizon", "model", "accuracy_pct", "recall_pct", "f1_pct", "roc_auc", "brier_score", "ece_pp")],
      row.names = FALSE)
cat("\nSaved reports/r_model_comparison.csv and reports/r_coefficients_odds_ratios.csv\n")
