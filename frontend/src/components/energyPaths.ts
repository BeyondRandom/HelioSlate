// Coordinates are in the 720 × 270 Blender render's projected space.
export const outlets = {
  solar: [120, 207.5, 317, 215],
  grid: [403, 215, 600, 207.5],
} as const;

export function flowSpeed(watts: number | null, reverse = false) {
  if (watts == null || !Number.isFinite(watts) || watts <= 0) return 0;
  return (reverse ? -1 : 1) * (42 + 91 * (1 - Math.exp(-watts / 2750)));
}

const bottom = 244;
const radius = 14;
const arcLength = (Math.PI * radius) / 2;

// Parametrize by distance so light travels at a constant speed around bends.
export function cablePositions([x, y, endX, endY]: readonly number[]) {
  const first = bottom - radius - y;
  const cross = endX - x - 2 * radius;
  const length = first + 2 * arcLength + cross + bottom - radius - endY;
  function point(distance: number) {
    if (distance < first) return [x, y + distance];
    distance -= first;
    if (distance < arcLength) {
      const angle = distance / radius;
      return [x + radius * (1 - Math.cos(angle)), bottom - radius + radius * Math.sin(angle)];
    }
    distance -= arcLength;
    if (distance < cross) return [x + radius + distance, bottom];
    distance -= cross;
    if (distance < arcLength) {
      const angle = distance / radius;
      return [endX - radius + radius * Math.sin(angle), bottom - radius * (1 - Math.cos(angle))];
    }
    return [endX, bottom - radius - (distance - arcLength)];
  }
  return { length, point };
}
