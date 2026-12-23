# Put SummarIQ online

One container has the page and the API. Only the page is public. It works without a model or an
API key: the "Summarizer" tab stays hidden until a model is set.

## Which host

| | Google Cloud Run | Render, free plan |
|---|---|---|
| A new comparison, measured in a container of that size | 15 seconds (1 CPU, 1 GB) | 155 seconds (0.1 CPU, 512 MB) |
| The six examples, and pairs compared before | at once | at once |
| First visit after a pause | a few seconds | about a minute |
| Cost | free up to a monthly limit, then it costs money | free, and slow instead of costing more |

Both forget their files when nobody uses the app. Saved comparisons and the daily counts then start
again, and feedback would be lost. So feedback goes to GitHub issues there. The examples come
with the app.

## Google Cloud Run

You need a Google account with billing turned on.

1. Create a project on https://console.cloud.google.com.
2. Under Billing, add a budget with an e-mail alert, for example at 1 dollar. **An alert does not
   stop the costs.** To stop them, delete the service.
3. Open Cloud Run and create a service that deploys from a GitHub repository. Choose
   `SummarIQ`, the branch `^master$`, the build type Dockerfile and the source location `/Dockerfile`.
4. Settings of the service:

   | Setting | Value | Why |
   |---|---|---|
   | Authentication | allow public access | anyone can open the page |
   | Billing | request-based | nothing to pay while nobody uses it |
   | Memory, CPU | 1 GiB, 1 | a comparison needs about 300 MB |
   | Minimum instances | 0 | |
   | **Maximum instances** | **1** | the limits and the pause between arXiv requests work per instance |
   | Request timeout | 600 seconds | |

5. Environment variables:

   | Name | Value |
   |---|---|
   | `SUMMARIQ_FEEDBACK_URL` | `https://github.com/Satyabratadas/SummarIQ/issues` |
   | `SUMMARIQ_PROXIES` | `1`, then check it as described below |

An open browser tab can keep the instance busy, and that time counts too.

## Render

1. Sign in on https://render.com with GitHub.
2. Choose New, Blueprint, and this repository. The settings are in [render.yaml](../render.yaml).

## Check the limit per visitor

The host stands between the visitor and the app, and `SUMMARIQ_PROXIES` says how many addresses it
adds to `X-Forwarded-For`. If the number is wrong, all visitors count as one, or a visitor can
make up an address. To check it:

1. Set `SUMMARIQ_VISITOR_LIMIT` to `1`.
2. Compare two pairs that are not examples. The second must be refused.
3. Compare another pair from a phone without Wi-Fi. It must work. If it is refused, all visitors
   count as one: raise `SUMMARIQ_PROXIES` by one and start again.
4. Set `SUMMARIQ_VISITOR_LIMIT` back to `20`.

## Turn on the summarizer later

Set `SUMMARIQ_LLM_URL`, `SUMMARIQ_LLM_API_KEY` and `SUMMARIQ_LLM_MODEL`. Keep the key in the secret
settings of the host, never in the repository.
