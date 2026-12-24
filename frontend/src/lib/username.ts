export const USERNAME_KEY = "chess-helper-username";

export function storedUsername(): string | null {
  try {
    return localStorage.getItem(USERNAME_KEY);
  } catch {
    return null;
  }
}
