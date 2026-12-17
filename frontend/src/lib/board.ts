export type Orientation = "white" | "black";

/** Convert a colour from the API into a board orientation. */
export function orientationFor(color: string | null | undefined): Orientation {
  return color === "black" ? "black" : "white";
}

export function oppositeOrientation(orientation: Orientation): Orientation {
  return orientation === "white" ? "black" : "white";
}
