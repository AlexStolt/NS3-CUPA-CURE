library(ggplot2)
library(dplyr)

# ---- helper: KDE -> CDF with simple cropping to [0,1] ----
smooth_cdf_crop <- function(path, label = basename(path), n = 2048, bw = 0.15) {
  txt  <- paste(readLines(path, warn = FALSE), collapse = " ")
  vals <- as.numeric(strsplit(gsub("\\[|\\]", " ", txt), "\\s+")[[1]])
  vals <- vals[!is.na(vals)]
  vals <- pmin(pmax(vals, 0), 1)

  dens <- density(vals, n = n, bw = bw)
  keep <- dens$x >= 0 & dens$x <= 1
  x <- dens$x[keep]; y <- dens$y[keep]

  dx <- mean(diff(x))
  mass <- sum(y) * dx
  if (mass > 0) y <- y / mass
  cdf <- pmin(1, cumsum(y) * dx)

  data.frame(Source = label, Value = x, CDF = cdf)
}

manual_indices <- list(
  "32 (20%)"   = c(300, 500, 700, 900),
  "32 (80%)"   = c(340, 500, 650, 800),
  "300 (20%)"  = c(340, 600, 750),
  "300 (80%)"  = c(500, 700, 800, 900, 980)
)


files <- c(
  "32 (20%)"  = "results/CURE/Multi-Group/32/stochastic/100-20/bler.txt",
  "32 (80%)"  = "results/CURE/Multi-Group/32/stochastic/100-80/bler.txt",
  "300 (20%)"  = "results/CURE/Multi-Group/300/stochastic/100-20/bler.txt",
  "300 (80%)"   = "results/CURE/Multi-Group/300/stochastic/100-80/bler.txt"
)


# files <- c(
#   "32 (20%)"  = "results/CURE/Multi-Group/32/stochastic/50-20/bler.txt",
#   "32 (80%)"  = "results/CURE/Multi-Group/32/stochastic/50-80/bler.txt",
#   "300 (20%)"  = "results/CURE/Multi-Group/300/stochastic/50-20/bler.txt",
#   "300 (80%)"   = "results/CURE/Multi-Group/300/stochastic/50-80/bler.txt"
# )


# files <- c(
#   "32 (20%)"  = "results/CURE-RT/32/100-20/bler.txt",
#   "32 (80%)"  = "results/CURE-RT/32/100-80/bler.txt",
#   "300 (20%)"  = "results/CURE-RT/300/100-20/bler.txt",
#   "300 (80%)"   = "results/CURE-RT/300/100-80/bler.txt"
# )

# files <- c(
#   "32 (20%)"  = "results/CURE-RT/32/50-20/bler.txt",
#   "32 (80%)"  = "results/CURE-RT/32/50-80/bler.txt",
#   "300 (20%)"  = "results/CURE-RT/300/50-20/bler.txt",
#   "300 (80%)"   = "results/CURE-RT/300/50-80/bler.txt"
# )

df_all <- bind_rows(lapply(seq_along(files), function(i) {
  smooth_cdf_crop(files[i], label = names(files)[i])
}))

# ---------------------- STYLE TO MATCH YOUR BASE LOOK ----------------------
# Big fonts, bold titles/labels, generous margins like par(mar=...)
theme_set(theme_minimal(base_size = 24))
theme_update(
  plot.title   = element_text(face = "bold", hjust = 0.5, margin = margin(b = 16)),
  axis.title   = element_text(face = "bold", margin = margin(t = 10, r = 10)),
  axis.text    = element_text(),
  legend.position = "right",
  legend.title = element_text(face = "bold"),
  panel.grid.minor = element_blank(),
  panel.grid.major = element_blank(),
  plot.margin = grid::unit(c(30, 22, 30, 22), "pt")  # top, right, bottom, left
)


df_points <- df_all %>%
  group_by(Source) %>%
  group_modify(function(.x, .g) {
    idx <- manual_indices[[as.character(.g$Source[1])]]
    dplyr::slice(.x, idx)
  }) %>%
  ungroup()


# 3) Plot: black lines + per-series shapes; legend hidden
p <- ggplot(df_all, aes(x = Value, y = CDF, linetype = Source, color = Source)) +
  geom_line(linewidth = 0.8) +
  geom_point(
    data = df_points, aes(shape = Source),   # <— no color mapping here
    size = 3, color = "black"                # <— force all points to black
  ) +
  scale_shape_manual(values = c(
    "32 (20%)"  = 5,
    "32 (80%)"  = 5,
    "300 (20%)" = 4,
    "300 (80%)" = 4
  )) +
  scale_linetype_manual(values = c(
    "32 (20%)"  = "solid",
    "32 (80%)"  = "solid",
    "300 (20%)" = "solid",
    "300 (80%)" = "solid"
  )) +
  scale_color_manual(values = c(
    "32 (20%)"  = "blue",
    "32 (80%)"  = "red",
    "300 (20%)" = "blue",
    "300 (80%)" = "red"
  )) +
  scale_y_continuous(breaks = seq(0, 1, 0.25), labels = seq(0, 1, 0.25)) +
  scale_x_continuous(breaks = seq(0, 1, 0.25), labels = seq(0, 100, 25)) +
  coord_cartesian(xlim = c(0, 1), ylim = c(0, 1)) +
  theme_minimal(base_size = 35) +
  theme(legend.position = "none") +
  labs(x = "BLER (%)", y = "CDF")


p # + theme(legend.position = "none") +
#   annotate("rect", xmin = 0.0, xmax = 0.32, ymin = 0.68, ymax = 1, fill = "white", colour = "black", linewidth = 0.5) +
#   annotate("text",  x = 0.03, y = 0.95, label = "TBS", hjust = 0, size = 10) +
#   annotate("point", x = 0.08, y = 0.85, shape = 5, size = 10) +
#   annotate("text",  x = 0.14, y = 0.85, label = "32", hjust = 0, size = 10) +
#   annotate("point", x = 0.08, y = 0.75, shape = 4, size = 10) +
#   annotate("text",  x = 0.14, y = 0.75, label = "300", hjust = 0, size = 10) +
  
#   theme(legend.position = "none") + 
#   annotate("rect", xmin = 0.32, xmax = 0.84, ymin = 0.68, ymax = 1, fill = "white", colour = "black", linewidth = 0.5) +
#   annotate("text", x = 0.34, y = 0.95, label = "CUPA UE %", hjust = 0, size = 10) +

#   annotate("segment", x = 0.38, xend = 0.45, y = 0.85, yend = 0.85, colour = "blue", linewidth = 1.5) +
#   annotate("text", x = 0.48, y = 0.85, label = "20", hjust = 0, size = 10) +
#   annotate("segment", x = 0.38, xend = 0.45, y = 0.75, yend = 0.75, colour = "red", linewidth = 1.5) +
#   annotate("text", x = 0.48, y = 0.75, label = "80", hjust = 0, size = 10)
 