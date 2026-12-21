# Offline change-point fits. Each row is just a sequence of counts. No calendar
# dates, PR identities, member measurements or Rust flags are passed to R.
suppressPackageStartupMessages(library(changepoint))
stopifnot(packageVersion("changepoint") == package_version("2.3"))
a <- commandArgs(trailingOnly = TRUE)
stopifnot(length(a) == 2L)
cat(R.version.string, ", changepoint ", as.character(packageVersion("changepoint")),
    ", zoo ", as.character(packageVersion("zoo")), "\n", sep = "")

locate <- function(z, method) {
  warning_codes <- character()
  ans <- tryCatch(
    withCallingHandlers(
      cpt.mean(z, penalty = "MBIC", pen.value = 0, method = method,
               Q = 5, test.stat = "Normal", class = FALSE),
      warning = function(w) {
        msg <- conditionMessage(w)
        if (!startsWith(msg, "The number of changepoints identified is Q,")) {
          stop(paste("unrecognized package warning", msg))
        }
        warning_codes <<- c(warning_codes, "cap")
        invokeRestart("muffleWarning")
      }),
    error = function(e) {
      message("failed ", method, " at input row ", row, " ", conditionMessage(e))
      NULL
    })
  if (is.null(ans)) return("failed")
  if (is.list(ans)) ans <- ans$cpts
  stopifnot(length(ans) > 0L, tail(ans, 1L) == length(z), !anyNA(ans),
            all(diff(ans) > 0), min(ans) >= 1, all(as.integer(ans) == ans))
  cp <- head(ans, -1L)
  status <- if (length(warning_codes)) "cap" else "ok"
  paste(c(status, cp), collapse = ",")
}

data <- readLines(a[1], warn = FALSE)
out <- character(length(data))
for (row in seq_along(data)) {
  x <- as.numeric(strsplit(data[row], " ", fixed = TRUE)[[1]])
  stopifnot(length(x) >= 24, all(is.finite(x)), all(x > 0))
  if (min(x) == max(x)) {
    out[row] <- "constant|constant"
  } else {
    z <- as.vector(scale(x))
    out[row] <- paste(locate(z, "BinSeg"), locate(z, "PELT"), sep = "|")
  }
  if (row %% 5000L == 0L) cat(row, "of", length(data), "\n")
}
writeLines(out, a[2])
cat(length(data), "input sequences\n")
