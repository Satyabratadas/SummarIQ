# Put SummarIQ online

One container has the page and the API. The public can reach the page and the parts of the API that
it uses, with the limits. It works without a model or an API key: "Summarize" stays hidden until a
model is set.

## Which host

| | Google Cloud Run | Render, free plan |
|---|---|---|
| A new comparison, measured in a container of that size | 15 seconds (1 CPU, 1 GB) | 155 seconds (0.1 CPU, 512 MB) |
| The six examples, and pairs compared before | at once | at once |
| First visit after a pause | a few seconds | about a minute |
| Cost | free up to a monthly limit, then it costs money | free, and slow instead of costing more |

Reading a PDF of 15 pages takes about 4 seconds of a whole processor, so a tenth of one is too slow
for PDFs.

Both hosts forget their files when nobody uses the app. Reviews, finished summaries and the daily
limits therefore need an online database.

## Database

1. Create a free account and a project on https://neon.com.
2. Copy the connection string. It has a password, so keep it secret.
3. For your own computer, put it in `deployment/.env`, with the quotes:
   `SUMMARIQ_FEEDBACK_DB="postgresql://..."`. On the host, add it as a secret, without quotes.

The tables are created when they are first used. Finished summaries are deleted after 90 days. Your
own computer and the host share the saved results and the daily limits when they use the same
database.

Read the reviews on the website of Neon, or with:

```
set -a; source deployment/.env; set +a
python -m src.reviews
```

Without this database, the feedback button opens `SUMMARIQ_FEEDBACK_URL`, such as the GitHub issues.

## Gemini, free or paid

| | Free plan | Paid plan |
|---|---|---|
| Visitors from the EEA, the UK and Switzerland | not allowed: set `SUMMARIQ_LLM_FREE_PLAN` to `1` | allowed: leave it empty |
| Papers of visitors | Google may use them to improve its products, and people may read them | not used for that |
| Cost | nothing | about 2 cents for a paper of 8 to 15 pages, measured in December 2026 |

With `SUMMARIQ_LLM_FREE_PLAN=1`, visitors from those countries only get what works without a model:
the comparison of optimizers from arXiv links or LaTeX files. The country comes from the address of the
visitor and a [free list](https://db-ip.com), so it is sometimes wrong, and a VPN gets around it. A
visitor whose country cannot be told is blocked too. The list is new each month. To use a newer one,
download the CSV file from https://db-ip.com/db/download/ip-to-country-lite and run
`python -m src.countries FILE.csv.gz`.

**To stay on the free plan, use one Google Cloud project for the Gemini key and another one for Cloud
Run.** Billing on the project of the key moves it to the paid plan.

Read the [terms](https://ai.google.dev/gemini-api/terms) before you go online. They also say that
users must be 18 or older, which the page tells them.

## Google Cloud Run

You need a Google account with billing turned on.

1. Create a new project on https://console.cloud.google.com, not the one of the Gemini key.
2. Under Billing, add a budget with an e-mail alert, for example at 1 dollar. **An alert does not
   stop the costs.** To stop them, delete the service.
3. Open Cloud Run and create a service that deploys from a GitHub repository. Choose
   `SummarIQ`, the branch `^main$`, the build type Dockerfile and the source location `/Dockerfile`.
   Take the region closest to the one of the Neon project.
4. Settings of the service:

   | Setting | Value | Why |
   |---|---|---|
   | Authentication | allow public access | anyone can open the page |
   | Billing | request-based | nothing to pay while nobody uses it |
   | Memory, CPU | 1 GiB, 1 | a comparison needs about 300 MB |
   | Minimum instances | 0 | |
   | **Maximum instances** | **1** | the limit per visitor and the pause between arXiv requests work per instance |
   | Request timeout | 600 seconds | |

5. Environment variables. Add the two secrets with "Reference a secret", not as plain text:

   | Name | Value |
   |---|---|
   | `SUMMARIQ_FEEDBACK_DB` | secret: the address from Neon |
   | `SUMMARIQ_LLM_API_KEY` | secret: the key from Google AI Studio |
   | `SUMMARIQ_LLM_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` |
   | `SUMMARIQ_LLM_MODEL` | the model name, as in your `deployment/.env` |
   | `SUMMARIQ_LLM_FREE_PLAN` | `1` on the free plan |
   | `SUMMARIQ_PROXIES` | `1`, then check it as described below |

## Render

1. Sign in on https://render.com with GitHub.
2. Choose New, Blueprint, and this repository. The settings are in [render.yaml](../render.yaml).
3. For summaries, add the four `SUMMARIQ_LLM_` variables from the table above and `SUMMARIQ_PROXIES`.

## Check how visitors are told apart

The host stands between the visitor and the app, and `SUMMARIQ_PROXIES` says how many addresses it
adds to `X-Forwarded-For`. The limit per visitor and the blocked countries both need the right number.
With `SUMMARIQ_LLM_FREE_PLAN=1`, check it from a country that is not blocked:

```
curl https://YOUR-ADDRESS/api/settings
curl -H "X-Forwarded-For: 91.0.0.1" https://YOUR-ADDRESS/api/settings
```

The second one pretends to come from Germany. Both must say `"country_blocked":false`.

- Both say `true`: the number is too low. Raise it by one.
- Only the second says `true`: the number is too high, and visitors can make up an address. Lower it
  by one.

Without the free plan, check the limit instead:

1. Set `SUMMARIQ_VISITOR_LIMIT` to `1`.
2. Compare two pairs that are not examples. The second must be refused.
3. Compare another pair from a phone without Wi-Fi. It must work. If it is refused, all visitors
   count as one: raise `SUMMARIQ_PROXIES` by one and start again.
4. Set `SUMMARIQ_VISITOR_LIMIT` back to `20`.
