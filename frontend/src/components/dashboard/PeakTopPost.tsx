import { InteractionTopPost } from "@/api";

export function PeakTopPost({ post, emptyLabel = "Nessun post interagito nel picco" }: {
  post: InteractionTopPost | null; emptyLabel?: string;
}) {
  if (!post) {
    return <div className="mt-1 text-sm text-muted-foreground">{emptyLabel}</div>;
  }
  return (
    <div className="mt-1">
      Post più interagito: <span className="font-medium">{post.author_handle}</span> — «{post.text}» · {post.interactions.toLocaleString("it-IT")} interazioni ({post.share_pct}% del totale)
      {post.url && (
        <> · <a href={post.url} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">apri</a></>
      )}
    </div>
  );
}
