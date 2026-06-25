export function nameMatches(input: string, name: string): boolean {
  return input.trim() === name.trim() && input.trim() !== "";
}
