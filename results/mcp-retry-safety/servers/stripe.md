# Stripe: what happens when an agent sends the same change twice

Code read: [stripe/ai](https://github.com/stripe/ai) at commit `72d20b9aa5` (2026-02-03). We read the code. We did not run it.

Scope: LAST PUBLIC VERSION, NOT THE CURRENT SERVER. Current tools exist only on the remote server mcp.stripe.com (docs list stripe_api_write = any POST/PATCH/PUT/DELETE, send_money, transfer_money and others); its code was not found public and is not judged here. HEAD 335fe82 has only a README in tools/. The final npm @stripe/mcp 0.3.4 (tag ai-packages-final) is a stdio proxy that only forwards to mcp.stripe.com. Read: commit 72d20b9, parent of dd624f5 'Migrate from API to MCP', the last source whose tools call Stripe locally (22 tools, 12 change something, all 12 listed; 10 reads left out; register-paid-tool.ts is a library helper, not an @stripe/mcp tool). Published @stripe/mcp 0.2.5 resolves agent-toolkit ^0.7.11; compared with 0.7.12 (gitHead 36a7916d) the differences in these folders are type/field renames and version strings.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Done twice | 7 |
| Depends on the input | 3 |
| Refused | 1 |
| Unknown | 1 |

## The server itself

- Sends a request again by itself: Yes, with a key, so the repeat is harmless. stripe-node 17.5.0 is created without maxNetworkRetries, so its default (2, the argument on the line after props.maxNetworkRetries) applies: connection errors, 409, 5xx (unless stripe-should-retry says no). POSTs carry one stripe-node-retry-<uuid> key across those retries.
- Timeout: 80 s. Library default per attempt; the server does not change it.
- Idempotency key: sent. Only the library's own key, random and new for every tool call, on POST. No tool accepts a key and the server passes none, so it does not stop an agent's second call. DELETE (cancel_subscription) sends none.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `create_customer` | Done twice | Confirmed: Stripe says only reusing the same idempotency key avoids a second object, and stripe-node sends a new key on each tool call. | correct | list_customers | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/customers/createCustomer.ts#L36) |
| `create_product` | Done twice | Confirmed: Stripe says only reusing the same idempotency key avoids a second object, and stripe-node sends a new key on each tool call. | correct | list_products | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/products/createProduct.ts#L19) |
| `create_price` | Done twice | Confirmed: Stripe says only reusing the same idempotency key avoids a second object, and stripe-node sends a new key on each tool call. | correct | list_prices | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/prices/createPrice.ts#L21) |
| `create_payment_link` | Done twice | Confirmed: Stripe says only reusing the same idempotency key avoids a second object, and stripe-node sends a new key on each tool call. | correct | - | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/paymentLinks/createPaymentLink.ts#L21) |
| `create_invoice` | Done twice | Confirmed: Stripe says only reusing the same idempotency key avoids a second object, and stripe-node sends a new key on each tool call. | correct | list_invoices | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/invoices/createInvoice.ts#L59) |
| `create_invoice_item` | Done twice | Confirmed: Stripe says only reusing the same idempotency key avoids a second object, and stripe-node sends a new key on each tool call. | correct | - | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/invoiceItems/createInvoiceItem.ts#L16) |
| `create_coupon` | Done twice | Confirmed: Stripe says only reusing the same idempotency key avoids a second object, and stripe-node sends a new key on each tool call. | correct | list_coupons | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/coupons/createCoupon.ts#L78) |
| `finalize_invoice` | Refused | The API finalizes a draft only; after the first call the invoice is open, so a second finalize is refused and the state stays. | correct | list_invoices | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/invoices/finalizeInvoice.ts#L26) |
| `create_refund` | Depends on the input | amount omitted (full refund): the second call is refused, the charge is already refunded (refused). amount set and no more than what is still unrefunded (partial refund): a second refund is made (done twice). amount larger than what remains: error. | correct | - | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/refunds/createRefund.ts#L21) |
| `update_subscription` | Depends on the input | items with an id and new quantity or price: same values are set again (stays one). items with deleted=true: the item is already gone on the second call, expected to add no further change. items with a price and no id: Stripe adds a new item; whether a second identical add is refused or duplicated is not settled by the docs opened. | contradicts the code | list_subscriptions | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/subscriptions/updateSubscription.ts#L28) |
| `update_dispute` | Depends on the input | submit omitted (the API default is true) or true: evidence goes to the bank, which can happen only once, so the second call is refused (refused). submit=false: the same evidence is staged again (stays one). | contradicts the code | list_disputes | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/disputes/updateDispute.ts#L75) |
| `cancel_subscription` | Unknown | Stripe calls DELETE idempotent by definition, so there is no further effect, but no page opened says whether a second cancel returns success or an error. | correct | list_subscriptions | [code](https://github.com/stripe/ai-lasttools/blob/72d20b9aa5dc515ac79ebfb76784ff035d2f0929/tools/typescript/src/shared/subscriptions/cancelSubscription.ts#L14) |

## A fix

- Take an idempotency key as a tool argument and pass it to the API, instead of a new key for every tool call. Stripe's API already supports this. Issue #402 asks for the same.
- Return a timeout as an error (isError) that says the outcome is not known.
- This is about the last public version that ran the tools itself. The remote server at mcp.stripe.com is not public and was not read.

## Already reported by others

- [Agent-level retry creates duplicate charges ,  no idempotency guard above the tool layer](https://github.com/stripe/ai/issues/402) by azender1 (open): Same question, already reported: SDK key is new per invocation.
- [fix: idempotency guard for agent retries (#402) + pagination for list tools (#388)](https://github.com/stripe/ai/pull/419) by originaljayeshsharma (closed): Proposed guard, closed without merge.
- [fix(mcp): reply with an error when forwarding a request fails](https://github.com/stripe/ai/pull/542) by JonSnow1807 (closed): Final local proxy drops a request silently on forward failure; closed without merge.
- [@stripe/mcp proxy drops title and annotations from mcp.stripe.com tools](https://github.com/stripe/ai/issues/583) by kaspermuutra-dotcom (closed): Hints lost in the local package.
- [connect-recommend charge-patterns: transfers and refunds in webhook handlers have no idempotency key](https://github.com/stripe/ai/issues/612) by JacobTRND (open): Same gap in Stripe's agent skill samples.

## What we are not certain of

- The remote server may add keys or confirmation steps; its code is not public here. Docs say some actions, including refunds, need human confirmation there.
- cancel_subscription second reply and update_subscription price-without-id behaviour not stated in the pages opened.
- finalize_invoice 'refused' is read from the draft-to-open transition, not from an explicit error statement.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
