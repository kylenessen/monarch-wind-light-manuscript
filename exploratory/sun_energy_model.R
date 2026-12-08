#!/usr/bin/env Rscript

# Exploratory: sun-exposed BI against expected solar energy.
#
# dni is clear-sky direct beam irradiance on a surface facing the sun (W/m2),
# a monotonic function of sun elevation. cum_energy is clear-sky direct beam
# energy received since sunrise that day (MJ/m2), a proxy for how much warming
# is already available to the cluster. The warming hypothesis predicts that
# energy is used more when little has been received yet, which should absorb
# the morning/afternoon difference.
#
# Same data, family, controls and random effects as sun_exposure_model.R.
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
    dni100 = dni / 100,
    period = factor(period, levels = c("afternoon", "morning")),
    deployment_id = factor(deployment_id),
    deployment_day_id = factor(deployment_day_id)
  )

ctrl <- paste("s(log_bi, k = 5) + maximum_wind_gust_m_s +",
              "s(deployment_id, bs = 're') + s(deployment_day_id, bs = 're')")
rhs <- c(
  elevation        = "s(elevation, k = 6)",
  energy           = "s(dni, k = 6)",
  energy_linear    = "dni100",
  energy_period    = "s(dni, k = 6) + period",
  energy_by_period = "period + s(dni, by = period, k = 6)",
  energy_cumulative = "s(dni, k = 6) + s(cum_energy, k = 6)",
  energy_x_cumulative = "te(dni, cum_energy, k = c(5, 5))",
  energy_cumulative_period = "s(dni, k = 6) + s(cum_energy, k = 6) + period",
  energy_hours_since_sunrise = "s(dni, k = 6) + s(hours_since_sunrise, k = 6)",
  energy_x_hours_since_sunrise = "te(dni, hours_since_sunrise, k = c(5, 5))",
  energy_x_temperature = "s(dni, k = 6) + s(mean_temperature_c, k = 5) + ti(dni, mean_temperature_c, k = c(5, 5))"
)
forms <- setNames(paste("sun ~", rhs, "+", ctrl), names(rhs))
fit <- function(f, method) gam(as.formula(f), data = d, family = tw(), method = method)

ml <- lapply(forms, fit, method = "ML")
cmp <- tibble(model = names(ml), terms = rhs,
              edf = sapply(ml, function(m) sum(m$edf)), AIC = sapply(ml, AIC)) %>%
  mutate(delta_AIC = AIC - min(AIC)) %>%
  arrange(AIC)
print(cmp %>% select(-terms), n = Inf)
write_csv(cmp, file.path(out_dir, "sun_energy_model_comparison.csv"))

reml <- lapply(forms, fit, method = "REML")
period_row <- function(m) {
  s <- summary(reml[[m]])$p.table["periodmorning", ]
  tibble(model = m, ratio = exp(s[1]), low = exp(s[1] - 1.96 * s[2]),
         high = exp(s[1] + 1.96 * s[2]), p = s[4])
}
period_effects <- bind_rows(lapply(c("energy_period", "energy_cumulative_period"), period_row))
cat("\nMorning vs afternoon at equal expected energy\n")
print(period_effects)
write_csv(period_effects, file.path(out_dir, "sun_energy_period_effect.csv"))

cat("\nLinear energy term: per 100 W/m2\n")
print(summary(reml$energy_linear)$p.table["dni100", ])
cat("\nCumulative energy model\n")
print(summary(reml$energy_cumulative)$s.table)
cat("\nConcurvity (estimate), cumulative energy model\n")
print(round(concurvity(reml$energy_cumulative, full = TRUE)[, 1:3], 2))

typical <- function(df) df %>% mutate(
  log_bi = median(d$log_bi),
  maximum_wind_gust_m_s = median(d$maximum_wind_gust_m_s),
  deployment_id = d$deployment_id[1], deployment_day_id = d$deployment_day_id[1])

# Partial effect of energy already received, on the multiplicative scale.
ce <- tibble(cum_energy = seq(0, 21, by = 0.25), dni = median(d$dni)) %>% typical()
pc <- predict(reml$energy_cumulative, ce, type = "terms", se.fit = TRUE,
              terms = "s(cum_energy)")
ce <- ce %>% mutate(effect = exp(as.numeric(pc$fit)),
                    low = exp(as.numeric(pc$fit - 1.96 * pc$se.fit)),
                    high = exp(as.numeric(pc$fit + 1.96 * pc$se.fit)))
write_csv(ce, file.path(out_dir, "sun_energy_cumulative_effect.csv"))

gb <- ggplot(ce, aes(cum_energy, effect)) +
  geom_hline(yintercept = 1, color = "#8a8a8a", linetype = "dashed") +
  geom_ribbon(aes(ymin = low, ymax = high), fill = "#a0522d", alpha = 0.2) +
  geom_line(color = "#a0522d", linewidth = 1.1) +
  geom_rug(data = d, aes(x = cum_energy), inherit.aes = FALSE, alpha = 0.15, length = unit(0.03, "npc")) +
  scale_y_log10() +
  labs(x = "Expected direct solar energy received since sunrise (MJ/m²)",
       y = "Multiplier on\nsun-exposed BI (log scale)",
       title = "Sun-exposed BI against energy already received that day, at equal instantaneous sunlight") +
  theme_classic(base_size = 10) +
  theme(plot.title = element_text(size = 10))
ggsave(here("exploratory", "sun_energy_model.png"), gb, width = 7.5, height = 3.8, dpi = 200)
