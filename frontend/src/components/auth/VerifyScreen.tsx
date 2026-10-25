import { useEffect, useState } from "react";
import { verifyEmail } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function VerifyScreen({ token }: { token: string }) {
  const [status, setStatus] = useState<"loading" | "ok" | "error">("loading");

  useEffect(() => {
    verifyEmail(token)
      .then(() => setStatus("ok"))
      .catch(() => setStatus("error"));
  }, [token]);

  return (
    <div className="grid min-h-screen place-items-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-lg text-center">Verifica email</CardTitle>
        </CardHeader>
        <CardContent className="text-center space-y-3">
          {status === "loading" && <p className="text-sm text-muted-foreground">Verifica in corso…</p>}
          {status === "ok" && (
            <>
              <p className="text-sm text-green-600">Email verificata con successo.</p>
              <a href="/" className="text-sm text-primary hover:underline block">
                Accedi all'app
              </a>
            </>
          )}
          {status === "error" && <p className="text-sm text-red-600">Token non valido o scaduto.</p>}
        </CardContent>
      </Card>
    </div>
  );
}
