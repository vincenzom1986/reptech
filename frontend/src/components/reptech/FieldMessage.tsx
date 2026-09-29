/** Messaggio di errore di un campo, annunciato dagli screen reader (role="alert", WCAG 3.3.1). */
export function FieldMessage({ id, message }: { id: string; message: string | null }) {
  if (!message) return null;
  return <p id={id} role="alert" className="text-xs text-destructive">{message}</p>;
}
