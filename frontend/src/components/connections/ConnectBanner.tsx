import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export function ConnectBanner({ onGo }: { onGo: () => void }) {
  return (
    <Card>
      <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3">
        <p className="text-sm text-muted-foreground">Vuoi collegare una fonte (Brandwatch, feed, API)? Le trovi in Collegamenti.</p>
        <Button variant="outline" size="sm" onClick={onGo}>Vai a Collegamenti</Button>
      </CardContent>
    </Card>
  );
}
