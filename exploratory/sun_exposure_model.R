#!/usr/bin/env Rscript

# Exploratory: does time of day predict sun-exposed BI beyond sun elevation?
#
# Response is sun-exposed BI in each photo of the 30-minute analysis input.
# Tweedie GAMs (mgcv) with deployment and deployment-day random effects.
# The deployment-day effect absorbs day-to-day differences such as cloud cover.
# Photos with no visible butterflies are excluded because nothing can be in sun.
#
#   M0  elevation only: s(elevation) + s(log1p(total BI)) + wind
#   M1  M0 + morning/afternoon
#   M2  separate elevation curves for morning and afternoon
#   T*  the same with s(temperature) added
#
# Run prepare_sun_model.py first. Not part of the manuscript analysis.

suppressPackageStartupMessages({
  library(dplyr)
  library(ggplot2)
  library(here)
  library(mgcv)
  library(patchwork)
  library(readr)
})

out_dir <- here("exploratory", "outputs")
d <- read_csv(file.path(out_dir, "sun_model_input.csv"), show_col_types = FALSE) %>%
  filter(current_bi > 0) %>%
  mutate(
    sun = current_sun_exposed_bi,
    log_bi = log1p(current_bi),
    period = factor(period, levels = c("afternoon", "morning")),
    deployment_id = factor(deployment_id),
    deployment_day_id = factor(deployment_day_id)
  ) %>%
  arrange(deployment_day_id, observation_order)
cat(nrow(d), "photos with butterflies,", sum(d$sun > 0), "with sun,",
    nlevels(d$deployment_day_id), "deployment-days\n\n")

re <- "s(deployment_id, bs = 're') + s(deployment_day_id, bs = 're')"
base <- "s(log_bi, k = 5) + maximum_wind_gust_m_s"
temp <- "s(mean_temperature_c, k = 5)"
forms <- list(
  M0 = paste("sun ~ s(elevation, k = 6) +", base, "+", re),
  M1 = paste("sun ~ period + s(elevation, k = 6) +", base, "+", re),
  M2 = paste("sun ~ period + s(elevation, by = period, k = 6) +", base, "+", re),
  T0 = paste("sun ~ s(elevation, k = 6) +", base, "+", temp, "+", re),
  T1 = paste("sun ~ period + s(elevation, k = 6) +", base, "+", temp, "+", re),
  T2 = paste("sun ~ period + s(elevation, by = period, k = 6) +", base, "+", temp, "+", re)
)
fit <- function(f, method) gam(as.formula(f), data = d, family = tw(), method = method)

# Model comparison under ML, estimates under REML.
ml <- lapply(forms, fit, method = "ML")
cmp <- tibble(model = names(ml), AIC = sapply(ml, AIC)) %>%
  group_by(temperature = substr(model, 1, 1) == "T") %>%
  mutate(delta_AIC = AIC - min(AIC)) %>%
  ungroup()
print(cmp, n = Inf)

reml <- lapply(forms[c("M1", "T1", "M2", "T2")], fit, method = "REML")
period_effect <- bind_rows(lapply(names(reml)[1:2], function(m) {
  s <- summary(reml[[m]])$p.table["periodmorning", ]
  tibble(model = m, ratio = exp(s[1]), low = exp(s[1] - 1.96 * s[2]),
         high = exp(s[1] + 1.96 * s[2]), p = s[4])
}))
cat("\nMorning vs afternoon, multiplicative effect on sun-exposed BI at equal elevation\n")
print(period_effect)
cat("\n")
print(summary(reml$M1))

# Residual autocorrelation between consecutive photos within a day.
lag1 <- function(model) {
  r <- residuals(model, type = "pearson")
  same_day <- c(FALSE, d$deployment_day_id[-1] == d$deployment_day_id[-nrow(d)] &
                  diff(d$observation_order) == 1)
  cor(r[which(same_day)], r[which(same_day) - 1])
}
rho <- lag1(reml$M1)
cat(sprintf("\nLag-1 residual correlation within day (M1): %.2f\n", rho))

# Sensitivity: AR1 within day, fitted by PQL as in the manuscript models.
# Tweedie power fixed at the M1 estimate. Random effects are nested.
p_tw <- reml$M1$family$getTheta(TRUE)
ar <- gamm(
  sun ~ period + s(elevation, k = 6) + s(log_bi, k = 5) + maximum_wind_gust_m_s,
  data = d, family = Tweedie(p = p_tw),
  random = list(deployment_id = ~1, deployment_day_id = ~1),
  correlation = corAR1(form = ~ observation_order | deployment_id/deployment_day_id),
  verbosePQL = FALSE
)
s <- summary(ar$gam)$p.table["periodmorning", ]
phi <- coef(ar$lme$modelStruct$corStruct, unconstrained = FALSE)
cat(sprintf("M1 by gamm with AR1 (phi = %.2f): ratio %.2f (%.2f to %.2f), p = %.2g\n\n",
            phi, exp(s[1]), exp(s[1] - 1.96 * s[2]), exp(s[1] + 1.96 * s[2]), s[4]))

# Predictions for 2024-01-05 at the grove, other variables at typical values.
grid <- read_csv(file.path(out_dir, "sun_model_grid.csv"), show_col_types = FALSE) %>%
  mutate(
    period = factor(period, levels = levels(d$period)),
    log_bi = median(d$log_bi),
    maximum_wind_gust_m_s = median(d$maximum_wind_gust_m_s),
    mean_temperature_c = median(d$mean_temperature_c),
    deployment_id = d$deployment_id[1],
    deployment_day_id = d$deployment_day_id[1]
  )
reml$M0 <- fit(forms$M0, "REML")
predict_curve <- function(model, label) {
  p <- predict(model, grid, type = "link", se.fit = TRUE,
               exclude = c("s(deployment_id)", "s(deployment_day_id)"))
  grid %>% transmute(clock_hour, period, model = label,
                     fit = exp(as.numeric(p$fit)),
                     low = exp(as.numeric(p$fit - 1.96 * p$se.fit)),
                     high = exp(as.numeric(p$fit + 1.96 * p$se.fit)))
}
curves <- bind_rows(
  predict_curve(reml$M0, "Sun elevation only"),
  predict_curve(reml$M2, "Separate morning and afternoon curves")
)
write_csv(curves, file.path(out_dir, "sun_model_predictions.csv"))
write_csv(cmp, file.path(out_dir, "sun_model_comparison.csv"))
write_csv(period_effect, file.path(out_dir, "sun_model_period_effect.csv"))

# Morning / afternoon ratio at equal elevation from M2, with CI from the
# linear predictor difference (random effects and shared terms cancel).
ratio_grid <- tibble(elevation = seq(3, 36, by = 0.5)) %>%
  mutate(log_bi = median(d$log_bi),
         maximum_wind_gust_m_s = median(d$maximum_wind_gust_m_s),
         deployment_id = d$deployment_id[1], deployment_day_id = d$deployment_day_id[1])
Xm <- predict(reml$M2, mutate(ratio_grid, period = factor("morning", levels(d$period))),
              type = "lpmatrix")
Xa <- predict(reml$M2, mutate(ratio_grid, period = factor("afternoon", levels(d$period))),
              type = "lpmatrix")
Xd <- Xm - Xa
est <- as.numeric(Xd %*% coef(reml$M2))
se <- sqrt(rowSums((Xd %*% vcov(reml$M2)) * Xd))
ratio_curve <- ratio_grid %>%
  transmute(elevation, ratio = exp(est), low = exp(est - 1.96 * se), high = exp(est + 1.96 * se))
write_csv(ratio_curve, file.path(out_dir, "sun_model_ratio_by_elevation.csv"))

cols <- c("Sun elevation only" = "#8a8a8a", "Separate morning and afternoon curves" = "#d98a1c")
pe <- period_effect %>% filter(model == "M1")
ga <- ggplot(curves, aes(clock_hour, fit, color = model, group = interaction(model, period))) +
  geom_line(linewidth = 1.1) +
  scale_color_manual(values = cols, name = NULL) +
  scale_x_continuous(breaks = 7:17, labels = sprintf("%02d:00", 7:17)) +
  labs(x = "Time of day", y = "Predicted sun-exposed\nBI per photo",
       title = "A. Predicted through a mid-season day, other variables at typical values") +
  theme_classic(base_size = 10) +
  theme(legend.position = "top", legend.justification = "left",
        axis.text.x = element_text(angle = 45, hjust = 1),
        plot.title = element_text(size = 10))
gb <- ggplot(ratio_curve, aes(elevation, ratio)) +
  geom_hline(yintercept = 1, color = "#8a8a8a", linetype = "dashed") +
  geom_ribbon(aes(ymin = low, ymax = high), fill = "#d98a1c", alpha = 0.2) +
  geom_line(color = "#d98a1c", linewidth = 1.1) +
  scale_y_log10(breaks = c(0.125, 0.25, 0.5, 1, 2, 4, 8, 16), labels = c("1/8", "1/4", "1/2", "1", "2", "4", "8", "16")) +
  labs(x = "Sun elevation (degrees)", y = "Morning / afternoon\n(log scale)",
       title = sprintf(paste0("B. Morning relative to afternoon at the same sun elevation, ",
                              "%.1f times on average (95%% CI %.1f to %.1f)"),
                       pe$ratio, pe$low, pe$high)) +
  theme_classic(base_size = 10) +
  theme(plot.title = element_text(size = 10))
ggsave(here("exploratory", "sun_exposure_model.png"), ga / gb,
       width = 7.5, height = 6.5, dpi = 200)

# Basic Tweedie check: observed vs expected share of zeros.
p0 <- exp(-(fitted(reml$M1)^(2 - reml$M1$family$getTheta(TRUE))) /
            (reml$M1$sig2 * (2 - reml$M1$family$getTheta(TRUE))))
cat(sprintf("Zeros observed %.1f%%, expected under M1 %.1f%%\n",
            100 * mean(d$sun == 0), 100 * mean(p0)))
