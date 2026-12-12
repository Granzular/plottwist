export function decimateStemPoints(points, maximumPoints) {
  if (!Array.isArray(points)) {
    throw new TypeError("Stem points must be an array.");
  }
  if (!Number.isSafeInteger(maximumPoints) || maximumPoints < 4) {
    throw new RangeError("Maximum stem points must be a safe integer of at least four.");
  }

  if (points.length <= maximumPoints) return points.slice();

  for (let index = 0; index < points.length; index += 1) {
    const point = points[index];
    if (
      point === null ||
      typeof point !== "object" ||
      typeof point.x !== "number" ||
      typeof point.y !== "number" ||
      !Number.isFinite(point.x) ||
      !Number.isFinite(point.y)
    ) {
      throw new TypeError("Stem points must contain finite numeric x and y values.");
    }
    if (index > 0 && point.x <= points[index - 1].x) {
      throw new RangeError("Stem point coordinates must be strictly increasing.");
    }
  }

  const bucketCount = Math.max(1, Math.floor((maximumPoints - 2) / 2));
  const bucketSize = Math.ceil(points.length / bucketCount);
  const selected = new Set([0, points.length - 1]);

  for (let start = 0; start < points.length; start += bucketSize) {
    const end = Math.min(points.length, start + bucketSize);
    let minimumIndex = start;
    let maximumIndex = start;

    for (let index = start + 1; index < end; index += 1) {
      if (points[index].y < points[minimumIndex].y) minimumIndex = index;
      if (points[index].y > points[maximumIndex].y) maximumIndex = index;
    }

    selected.add(minimumIndex);
    selected.add(maximumIndex);
  }

  return [...selected]
    .sort((left, right) => left - right)
    .map((index) => points[index]);
}
