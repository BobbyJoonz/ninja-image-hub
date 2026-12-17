// ninja:browser-clean-env
// Playwright launches with process.env implicitly, which hands the gateway's secrets
// (API_KEY, CHATGPT_PASSWORD, CHATGPT_TOTP_SECRET, APP_SECRET, ...) to every Chrome
// child process. Both launch call sites pass an explicit filtered copy instead.
const NINJA_BROWSER_ENV_DENY = new Set([
  'API_KEY',
  'CHATGPT_PASSWORD',
  'CHATGPT_TOTP_SECRET',
  'CHATGPT_EMAIL',
  'APP_SECRET',
  'ADMIN_PASSWORD',
  'AGENT_API_KEY',
  'DATABASE_URL',
]);

function cleanEnv(source) {
  const output = {};
  if (!source || typeof source !== 'object') return output;
  for (const [key, value] of Object.entries(source)) {
    if (value === undefined) continue;
    if (NINJA_BROWSER_ENV_DENY.has(String(key).toUpperCase())) continue;
    output[key] = value;
  }
  return output;
}
