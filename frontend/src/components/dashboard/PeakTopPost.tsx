import { InteractionTopPost } from "@/api";
import { formatInt } from "@/lib/formatNumber";
import { safeHttpUrl } from "@/lib/safeUrl";

export function PeakTopPost({ post, nPosts, emptyLabel = "Nessun post interagito nel picco" }: {
  post: InteractionTopPost | null; nPosts?: number; emptyLabel?: string;
}) {
  if (!post) {
    return <div className="mt-1 text-sm text-muted-foreground">{emptyLabel}</div>;
  }
  return (
    <div className="mt-1 min-w-0 break-words">
      Post più interagito: <span className="font-medium">{post.author_handle}</span> — «{post.text}» · {formatInt(post.interactions)} interazioni ({post.share_pct}% del totale)
      {post.media_type && <> · Formato: <span className="font-medium">{post.media_type}</span></>}
      {nPosts !== undefined && (nPosts === 1
        ? <> · da 1 post soltanto</>
        : <> · 1 di {formatInt(nPosts)} post</>)}
      {safeHttpUrl(post.url) && (
        <> · <a href={safeHttpUrl(post.url) ?? undefined} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">apri</a></>
      )}
    </div>
  );
}
