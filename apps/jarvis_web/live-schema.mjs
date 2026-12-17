// Shared strict JSON wire validators for paired local Web UI modules.
// Rejects prototype tricks, accessors, symbols, sparse arrays and control characters.

export function exactRecord(value, keys, onInvalid) {
  if (
    value === null ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(value)) ||
    Reflect.ownKeys(value).length !== keys.length
  ) {
    onInvalid();
  }
  const descriptors = Object.getOwnPropertyDescriptors(value);
  if (
    keys.some(
      (key) =>
        !Object.hasOwn(descriptors, key) ||
        !descriptors[key].enumerable ||
        !Object.hasOwn(descriptors[key], "value"),
    )
  ) {
    onInvalid();
  }
  return Object.fromEntries(keys.map((key) => [key, descriptors[key].value]));
}

export function boundedArray(value, maximum, onInvalid) {
  if (
    !Array.isArray(value) ||
    Object.getPrototypeOf(value) !== Array.prototype ||
    value.length > maximum ||
    Reflect.ownKeys(value).length !== value.length + 1
  ) {
    onInvalid();
  }
  const descriptors = Object.getOwnPropertyDescriptors(value);
  return Array.from({ length: value.length }, (_, index) => {
    const item = descriptors[index];
    if (!item || !item.enumerable || !Object.hasOwn(item, "value")) onInvalid();
    return item.value;
  });
}

export function boundedText(value, maximum) {
  return (
    typeof value === "string" &&
    value.trim().length > 0 &&
    Array.from(value).length <= maximum &&
    !/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(value.replace(/[\r\n\t]/g, ""))
  );
}

export function isUtcTimestamp(value) {
  return (
    typeof value === "string" &&
    value.length <= 32 &&
    !value.startsWith("0000") &&
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(value) &&
    Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 19) === value.slice(0, 19)
  );
}

export function isStrictId(value, length, pattern) {
  return typeof value === "string" && value.length === length && pattern.test(value);
}

export function adaptivePollDelay(baseMs, attempt, maxMs = 1500) {
  if (!Number.isFinite(baseMs) || baseMs <= 0) return 0;
  const factor = attempt < 4 ? 1 : attempt < 12 ? 1.5 : 2;
  return Math.min(maxMs, Math.round(baseMs * factor));
}
