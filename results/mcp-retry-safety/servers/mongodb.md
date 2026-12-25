# MongoDB: what happens when an agent sends the same change twice

Code read: [mongodb-js/mongodb-mcp-server](https://github.com/mongodb-js/mongodb-mcp-server) at commit `b30919cf83` (2026-12-24). We read the code. We also ran this server: `insert-many` sent twice left two documents, or one when the document had its own `_id`. See [the run](../../redis-duplicate-writes/).

Scope: packages tools-mongodb, tools-atlas, tools-atlas-local with core and atlas-api-client, default config (not read-only). 56 tools exported, 29 change something (session-only connect tools included). drop-database, drop-collection, delete-many, drop-index, create-db-user, create-access-list and streams manage/teardown ask for confirmation only when the client supports elicitation. Retryable writes cover only the driver's own resend of one operation (same lsid/txnNumber, deduplicated by the MongoDB server); a second tool call by the agent is a new operation with a new txnNumber and new ObjectIds, so it is not deduplicated.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Depends on the input | 10 |
| Refused | 7 |
| Done twice | 6 |
| Stays one | 6 |

## The server itself

- Sends a request again by itself: Once, and the database ignores the repeat. The server does not set retryWrites, so the Node driver 7.10.0 default (true) applies: one resend of retryable writes (insertMany, single-document ops) deduplicated by lsid/txnNumber; multi update/delete are not retryable writes (overload errors may still be retried by the driver). Atlas Admin API calls (openapi-fetch 0.17.0) are sent once.
- Timeout: 120 s maxTimeMS on MongoDB operations; none set on Atlas API. maxTimeMS is server-side only and does not bound server selection or network time.
- Idempotency key: none. No tool accepts an idempotency key or sends one.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `insert-many` | Done twice | The driver adds a new ObjectId to each document without _id, so the second call inserts a second copy. It errors instead only if the caller supplied _id (or a unique index covers the data), which the tool neither requires nor recommends. | correct | find | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/create/insertMany.ts#L51) |
| `export` | Done twice | Every call names a new file with a fresh ObjectId, so a second export file appears. Database data is not changed. | contradicts the code | - | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/read/export.ts#L120) |
| `connect` | Done twice | Each call establishes another independent connection. | contradicts the code | list-connections | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/connect/connect.ts#L39) |
| `atlas-load-sample-dataset` | Done twice | Each call with clusterName POSTs a new load request. The spec lists a 409 without saying what causes it. Not confirmed in the vendor's docs. | correct | atlas-load-sample-dataset | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/create/loadSampleDataset.ts#L68) |
| `atlas-local-create-deployment` | Done twice | deploymentName is optional and not recommended, so without it each call makes another deployment; with it the second is refused on the name. | correct | atlas-local-list-deployments | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas-local/src/tools/create/createDeployment.ts#L25) |
| `atlas-local-connect-deployment` | Done twice | Calls connectionRegistry.connect each time, which adds a new entry. | contradicts the code | list-connections | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas-local/src/tools/connect/connectDeployment.ts#L64) |
| `create-collection` | Stays one | The create command with identical (here: no) options returns success if the collection exists. | safer than needed | list-collections | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/create/createCollection.ts#L36) |
| `delete-many` | Stays one | The second call matches nothing and reports success with 0 deleted (unless new matching documents arrived in between, which it would then delete). Multi-document deletes are not retryable writes. | safer than needed | count | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/delete/deleteMany.ts#L83) |
| `drop-collection` | Stays one | db.collection.drop() on a collection that does not exist still returns true. | safer than needed | list-collections | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/delete/dropCollection.ts#L36) |
| `drop-database` | Stays one | Plain dropDatabase; a second one finds nothing to drop. The docs page opened does not state the reply for a missing database. | safer than needed | list-databases | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/delete/dropDatabase.ts#L33) |
| `atlas-create-access-list` | Stays one | Re-adding the same entry replaces it in place (stated in the server's own helper). | safer than needed | atlas-inspect-access-list | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/create/createAccessList.ts#L85) |
| `atlas-connect-cluster` | Stays one | A repeat reuses the connecting/connected entry for the same cluster, so no second user; it may extend the IP entry expiry. After a failed or revoked entry a new user is created. | contradicts the code | list-connections | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/connect/connectCluster.ts#L299) |
| `rename-collection` | Refused | The second call finds no source collection; the handler returns "doesn't exist" as an error. | correct | list-collections | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/update/renameCollection.ts#L83) |
| `atlas-create-project` | Refused | A second project with the same name is refused (409 "A group with name ... already exists"). | correct | atlas-list-projects | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/create/createProject.ts#L39) |
| `atlas-create-free-cluster` | Refused | Same cluster name in the same project is refused ("A cluster named ... is already present"). The current IP access-list step before it is repeated harmlessly. | correct | atlas-inspect-cluster | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/create/createFreeCluster.ts#L62) |
| `atlas-create-cluster` | Refused | Same cluster name in the same project is refused ("A cluster named ... is already present"). The current IP access-list step before it is repeated harmlessly. | correct | atlas-inspect-cluster | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/create/createCluster.ts#L299) |
| `atlas-create-db-user` | Refused | The second call is refused (409 user already exists). If the password was generated, it was only in the lost reply. | correct | atlas-list-db-users | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/create/createDBUser.ts#L97) |
| `atlas-streams-teardown` | Refused | Plain DELETE; once gone, the second one targets a missing resource. Deletion is asynchronous for some kinds, so an early resend may be accepted. | correct | atlas-streams-discover | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/streams/teardown.ts#L175) |
| `atlas-local-delete-deployment` | Refused | The second delete gets "No such container", reported as not found. | correct | atlas-local-list-deployments | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas-local/src/atlasLocalTool.ts#L130) |
| `create-index` | Depends on the input | classic: an identical index already exists, the call succeeds and nothing changes (stays one). search / vectorSearch: a second index with the same name cannot be created (refused). | correct | collection-indexes | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/create/createIndex.ts#L266) |
| `drop-index` | Depends on the input | classic: MongoDB 8.3+ succeeds again (stays one), earlier versions return IndexNotFound (refused). search: the server lists the index first and returns an error if gone (refused). | correct | collection-indexes | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/delete/dropIndex.ts#L57) |
| `update-many` | Depends on the input | $set of fixed values: one. $inc, $push, $mul etc.: applied twice (done twice). upsert whose update moves the document out of the filter: a second document (done twice). Not a retryable write and no guard in the server. | correct | find | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/update/updateMany.ts#L94) |
| `aggregate` | Depends on the input | Plain reads: no change. $out replaces the target with the same result (stays one). $merge adds again or doubles values depending on whenMatched / _id and the pipeline (two or one). Clients with elicitation are asked before a write stage. | contradicts the code | find | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/read/aggregate.ts#L287) |
| `aggregate-db` | Depends on the input | Plain reads: no change. $out replaces the target with the same result (stays one). $merge adds again or doubles values depending on whenMatched / _id and the pipeline (two or one). Clients with elicitation are asked before a write stage. | contradicts the code | find | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/tools/read/aggregateDB.ts#L95) |
| `disconnect` | Depends on the input | Configured connection: closed again (stays one). Any other connectionId: already removed, "does not exist or has expired" (refused). | contradicts the code | list-connections | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-mongodb/src/common/connectionStore.ts#L252) |
| `atlas-pause-resume-cluster` | Depends on the input | PAUSE: a second pause is refused, already paused or not IDLE (refused). RESUME: a no-op if not paused (stays one). | correct | atlas-inspect-cluster | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/update/pauseResumeCluster.ts#L38) |
| `atlas-upgrade-cluster` | Depends on the input | Dedicated with same target values: PATCH to the same state (stays one). Explicit targetTier FLEX resent after it took effect: "already a Flex cluster" (refused). Free cluster with no targetTier: first call goes to FLEX; a resend after Atlas reports FLEX defaults to M10 Dedicated (a second, paid upgrade). | correct | atlas-inspect-cluster | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/update/upgradeCluster.ts#L360) |
| `atlas-streams-build` | Depends on the input | privatelink: plain POST with no name (done twice). workspace, connection, processor: named; the spec lists 409 for connection and processor and the server treats 409 as already existing, but no doc states the name rule. | correct | atlas-streams-discover | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/streams/build.ts#L1686) |
| `atlas-streams-manage` | Depends on the input | start-processor: "already running" (refused). stop-processor: "No action needed" (stays one). modify-processor, update-workspace, update-connection: same values again (one; modify with newName: old name gone, error). accept-peering / reject-peering: not settled. | correct | atlas-streams-discover | [code](https://github.com/mongodb-js/mongodb-mcp-server/blob/b30919cf83d83c085bef5e99be89222e759ffecf/packages/tools-atlas/src/tools/streams/manage.ts#L269) |

## A fix

- Say in the description of `insert-many` that a repeat inserts the documents again unless each one carries its own `_id`. Reported by aurumflux20 in issue #1432.
- Do not mark `aggregate` as read-only when the pipeline can contain $out or $merge.

## Already reported by others

- [insert-many duplicates documents on an agent retry (no idempotency guard)](https://github.com/mongodb-js/mongodb-mcp-server/issues/1432) by aurumflux20 (closed): Exactly this question; closed as not planned. Maintainer gagik: "It's valid to want to insert the same document multiple times."
- [fix: report per-index write errors and inserted count when insert-many partially fails](https://github.com/mongodb-js/mongodb-mcp-server/pull/1386) by innolope-dev (merged): Tells the agent which documents landed on a partial failure (not on a lost reply).
- [chore: add a default of 120s to timeoutMS MCP-710](https://github.com/mongodb-js/mongodb-mcp-server/pull/1725) by nirinchev (merged): Source of the 120 s server-side limit.

## What we are not certain of

- atlas-upgrade-cluster: depends on when Atlas starts reporting the cluster as FLEX; during the upgrade the second call may be refused.
- atlas-streams-build may be refused for duplicate names by Atlas (undocumented in pages opened).
- atlas-load-sample-dataset may be refused while a load runs.
- atlas-local duplicate-name refusal comes from Docker behaviour, not read in the atlas-local library.
- connect/disconnect/export marked wrong on the strict reading of readOnlyHint; they change no database data.
- create-collection on MongoDB versions older than the documented behaviour may return NamespaceExists.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
