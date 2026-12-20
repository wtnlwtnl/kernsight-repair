// Standalone lexical indicators. No text or names in the returned object.
// Call extract(text) on the public Git commit message, not the diff.
"use strict";

const patterns = {
  timeout: /\b(?:time[ -]?outs?|time[ds]? out|timing out)\b/i,
  stall: /\b(?:hang(?:ing|s)?|hung|stall(?:s|ed|ing)?|stuck|freez(?:e|es|ing)|froze[n]?|deadlock(?:s|ed|ing)?|indefinitely|forever|infinite)\b/i,
  performance: /\b(?:slow(?:er|est|ly|ness|downs?)?|long(?:er|est|[ -]running)?|elapsed|durations?|run[ -]?times?|performance|speed(?:s|up|ups)?|faster|time[ -]consuming)\b/i,
  instability: /\b(?:flak(?:y|iness|e|es|ing)|intermittent(?:ly)?|unreliable|occasional(?:ly)?|sometimes|sporadic(?:ally)?|random(?:ly)?)\b/i,
  failure: /\b(?:fail(?:ing|ed|ure|ures|s)?|errors?|cancel(?:l?ed|lation)?|terminat(?:e|ing|ed)|killed|broken|breaks?)\b/i,
  amount: /\b\d+(?:\.\d+)?[\t -]*(?:ms|milliseconds?|s|secs?|seconds?|m|mins?|minutes?|h|hrs?|hours?)\b/i,
  step: /\bsteps?\b/i,
};
function normalize(input) {
  if (typeof input !== "string") throw new TypeError("Expected commit text");
  return input.replace(/\r\n?/g, "\n").split("\n")
    .filter(line => !/^\s*(?:signed-off-by|co-authored-by|reviewed-by|ack(?:ed)?-by|tested-by|reported-by|suggested-by|helped-by|cc|thanks-to):/i.test(line))
    .join("\n").trim();
}
function terms(s) {
  return Object.keys(patterns).filter(k => patterns[k].test(s));
}
function extract(text) {
  const content = normalize(text);
  return {title: terms(content.split("\n")[0]), full: terms(content)};
}
if (typeof module !== "undefined") module.exports = { normalize, extract };
