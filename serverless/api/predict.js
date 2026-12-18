const model = require("../model.json");

const CATEGORIES = [
  "Films (English)",
  "Films (Non-English)",
  "TV (English)",
  "TV (Non-English)",
];

function clamp(value, lo, hi) {
  return Math.min(hi, Math.max(lo, value));
}

function band(prob) {
  if (prob < 0.3) return "위험";
  if (prob < 0.7) return "경계";
  return "안정";
}

function number(value, fallback) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

function predict(input) {
  const category = String(input.category || "Films (English)");
  if (!CATEGORIES.includes(category)) {
    throw new Error("category 값이 올바르지 않습니다: " + category);
  }
  const rank = clamp(Math.round(number(input.rank, 5)), 1, 10);
  const countries = clamp(Math.round(number(input.countries, 30)), 0, 94);
  const views = clamp(number(input.views, 5_000_000), 100_000, 100_000_000);

  const x = [rank, Math.log1p(views), countries];
  let z = model.intercept;
  for (let i = 0; i < model.num_cols.length; i += 1) {
    z += model.coef[i] * ((x[i] - model.mean[i]) / model.scale[i]);
  }
  for (let j = 0; j < model.dummy_cols.length; j += 1) {
    z += model.coef[model.num_cols.length + j] * (category === model.dummy_cols[j] ? 1 : 0);
  }
  const prob = 1 / (1 + Math.exp(-z));
  return { prob, band: band(prob) };
}

module.exports = async (req, res) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET,POST,OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  res.setHeader("Cache-Control", "public, max-age=300");

  if (req.method === "OPTIONS") {
    res.status(204).end();
    return;
  }

  let body = req.body;
  if (typeof body === "string") {
    try {
      body = JSON.parse(body);
    } catch {
      body = null;
    }
  }
  const src = req.method === "POST" ? (body || {}) : (req.query || {});

  try {
    if (Array.isArray(src.items)) {
      const results = src.items.map((item) => ({ ...item, ...predict(item) }));
      res.status(200).json({ model: model.model, results });
      return;
    }
    res.status(200).json({ model: model.model, ...predict(src) });
  } catch (error) {
    res.status(400).json({ error: String(error.message || error) });
  }
};

module.exports.predict = predict;
