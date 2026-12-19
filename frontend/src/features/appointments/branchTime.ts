/** Render a branch wall-clock time for datetime-local inputs. */
export function branchTimeInput(instant: Date, timezone: string): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(instant);
  const value = Object.fromEntries(parts.map(part => [part.type, part.value]));
  return `${value.year}-${value.month}-${value.day}T${value.hour}:${value.minute}`;
}

/** Resolve local input against the branch zone, including half-hour offsets and DST. */
export function branchInstant(input: string, timezone: string): string {
  const wall = Date.parse(input + ":00Z");
  if (!Number.isFinite(wall)) throw new Error("Enter a valid branch date and time.");
  const offsets = new Set<number>();
  for (const day of [-1, 0, 1]) {
    const sample = wall + day * 86400000;
    offsets.add(Date.parse(branchTimeInput(new Date(sample), timezone) + ":00Z") - sample);
  }
  const matches = [...offsets].map(offset => new Date(wall - offset))
    .filter(candidate => branchTimeInput(candidate, timezone) === input);
  if (matches.length !== 1) throw new Error("Choose another time. The branch clock skips or repeats this time.");
  return matches[0].toISOString();
}

/** First instant belonging to the local date, even when midnight is skipped by DST. */
export function branchDayBounds(date: string, timezone: string) {
  const nominal = Date.parse(date + "T00:00:00Z");
  const day = 86400000;
  const dateFormatter = new Intl.DateTimeFormat("en-CA", { timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit" });
  function firstInstant(utcDay: number) {
    const target = new Date(utcDay).toISOString().slice(0, 10);
    let low = utcDay - day;
    let high = utcDay + day;
    while (low < high) {
      const middle = low + Math.floor((high - low) / 2);
      if (dateFormatter.format(middle) < target) low = middle + 1;
      else high = middle;
    }
    return new Date(low);
  }
  return { start: firstInstant(nominal), end: firstInstant(nominal + day) };
}
