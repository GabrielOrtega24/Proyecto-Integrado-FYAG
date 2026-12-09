export function normalizeRut(value: string) {
  return value.replace(/\./g, "").replace(/\s/g, "").toUpperCase();
}

export function formatRut(value: string) {
  const cleaned = normalizeRut(value).replace(/-/g, "");
  if (cleaned.length < 2) return cleaned;
  const body = cleaned.slice(0, -1).replace(/\D/g, "");
  const checkDigit = cleaned.slice(-1).replace(/[^0-9K]/g, "");
  const groupedBody = body.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return checkDigit ? `${groupedBody}-${checkDigit}` : groupedBody;
}

export function isValidRut(value: string) {
  const rut = normalizeRut(value);
  if (!/^\d{7,8}-[\dK]$/.test(rut)) return false;

  const [body, checkDigit] = rut.split("-");
  let sum = 0;
  let multiplier = 2;
  for (let index = body.length - 1; index >= 0; index -= 1) {
    sum += Number(body[index]) * multiplier;
    multiplier = multiplier === 7 ? 2 : multiplier + 1;
  }
  const remainder = 11 - (sum % 11);
  const expected = remainder === 11 ? "0" : remainder === 10 ? "K" : String(remainder);
  return checkDigit === expected;
}
