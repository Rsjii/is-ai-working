# Notion: what happens when an agent sends the same change twice

Code read: [makenotion/notion-mcp-server](https://github.com/makenotion/notion-mcp-server) at commit `9508ae7c1b` (2026-12-18). We read the code. We did not run it.

Scope: Self-hosted server @ 2.7.0: 24 tools generated from scripts/notion-openapi.json, 10 change something (all listed), 14 read (including POST post-search and query-data-source). README says it is no longer actively maintained and points to the hosted Remote Notion MCP (mcp.notion.com), whose code was not found among makenotion's public repos; it is not judged here.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Done twice | 4 |
| Stays one | 3 |
| Depends on the input | 2 |
| Unknown | 1 |

## The server itself

- Sends a request again by itself: No. No retry code; axios 1.21.0 via openapi-client-axios 7.9.1 (axios.create with the server's config, no interceptor added by the server).
- Timeout: none set. axios default timeout 0 = no limit.
- Idempotency key: none. No key accepted or sent; the only per-call headers are Notion-Version, client info and Content-Type.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `API-post-page` | Done twice | POST with no key or check. Notion's docs say repeating a saved write applies it twice. | safer than needed | API-post-search | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L1218) |
| `API-patch-block-children` | Done twice | Append: the same blocks are added again. | safer than needed | API-get-block-children | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L739) |
| `API-create-a-comment` | Done twice | Plain create POST with no key or check. Not confirmed in the vendor's docs. | safer than needed | API-retrieve-a-comment | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L1515) |
| `API-create-a-data-source` | Done twice | Plain create POST with no key or check. Not confirmed in the vendor's docs. | safer than needed | API-post-search | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L1911) |
| `API-update-a-data-source` | Stays one | The same values are set again. A repeated removal or rename finds the old property gone, expected to change nothing more. | safer than needed | API-retrieve-a-data-source | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L1819) |
| `API-patch-page` | Stays one | Sets the same values again. | safer than needed | API-retrieve-a-page | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L1092) |
| `API-move-page` | Stays one | The parent is set to the same target again; whether Notion answers success or error is not stated. | safer than needed | API-retrieve-a-page | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L2138) |
| `API-update-a-block` | Depends on the input | Content update: the same values are set again (stays one). With in_trash true the block is trashed and the repeat returns 404 (refused). | safer than needed | API-retrieve-a-block | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L884) |
| `API-update-page-markdown` | Depends on the input | replace_content: same page again (stays one). update_content: if new_str no longer lets old_str match, validation_error (refused); if new_str still contains old_str, applied again (done twice); a mixed batch applies the matching edits and warns. insert_content: inserted again (done twice). replace_content_range: refused if the range no longer matches, otherwise the same text is written again. | correct | API-retrieve-page-markdown | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L2405) |
| `API-delete-a-block` | Unknown | The block is set in_trash=true, so nothing more is removed; no page opened says whether the second call succeeds or errors. | correct | API-retrieve-a-block | [code](https://github.com/makenotion/notion-mcp-server/blob/9508ae7c1b19baff04e247d864cf82cf42e53072/scripts/notion-openapi.json#L964) |

## A fix

- After a 503 or a dropped connection, say in the error that the page or comment may already be saved, and name the read tool to check with.
- Accept a caller-supplied key on create tools if the API can support one.

## Already reported by others

- [API errors come back as normal results, without isError](https://github.com/makenotion/notion-mcp-server/issues/382) by niksa90 (open): An agent cannot rely on isError to see a failed write.
- [Time out Notion API requests that never complete](https://github.com/makenotion/notion-mcp-server/pull/400) by ar70n (open): Confirms there is no request timeout.
- [POST read endpoints (post-search, query-data-source) are annotated destructiveHint: true](https://github.com/makenotion/notion-mcp-server/issues/368) by kaspermuutra-dotcom (open): Hints are derived from the HTTP verb only.
- [Tool annotations are derived from the HTTP verb, mislabelling search/query as destructive](https://github.com/makenotion/notion-mcp-server/issues/333) by danowenuk (open): Same.

## What we are not certain of

- Notion's error schemas list idempotency_key_reused, but no page opened documents a key for these endpoints; the server sends none.
- update-a-data-source repeat of a rename or removal, and second delete/move replies, are not stated in the docs.
- A dropped connection's exact text depends on the network error.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
