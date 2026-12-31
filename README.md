# GTM Tracking Auditor

[![Tests](https://github.com/yasmakia/gtm-tracking-auditor/actions/workflows/tests.yml/badge.svg)](https://github.com/yasmakia/gtm-tracking-auditor/actions/workflows/tests.yml)

**[Try the live demo](https://gtm-tracking-auditor.streamlit.app/)**: an example is ready, no install and no account needed. If the app is asleep, click the button to wake it up.

Compare a **Google Tag Manager container** with its **GA4 tracking plan**, and find what makes the data wrong: missing events, double counting, personal data, consent gaps.

Most tracking bugs don't throw an error. GTM looks fine, GA4 receives data, and the numbers are quietly wrong. This tool looks for those cases.

## How it works

```
GTM export (JSON) ──┐
                    ├──► 26 fixed rules ──► findings ──► retrieval in the notes ──► report with sources
Tracking plan (CSV) ┘                          │                    │
                                               └──► Claude (optional): plain-language impact
```

**Code decides, AI explains.** The rules are deterministic: the same container always gives the same findings. Claude only explains them, using the passages retrieved for each finding. It can't add a problem, and a citation that doesn't match a passage is removed.

The audit works fully without an API key.

## Try it

```bash
git clone https://github.com/yasmakia/gtm-tracking-auditor.git
cd gtm-tracking-auditor
python audit.py examples/container.json --plan examples/tracking_plan.csv
```

The command line needs Python 3.10+ and nothing else. See the result in [examples/sample-report.md](examples/sample-report.md): a fictional shop with deliberate mistakes.

With your own files:

```bash
# In GTM: Admin > Export Container
python audit.py my-container.json --plan my-plan.csv --out report.md

# In a CI pipeline: fail if a serious problem is found
python audit.py my-container.json --fail-on high
```

The tracking plan is a CSV with an `event_name` column, and optionally `parameters` separated by `;`. Files exported by a French Excel work too.

### With AI explanations or the web app

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="your-key"   # never commit it
python audit.py my-container.json --ai --language French
streamlit run app.py
```

Only the findings are sent to the API, including tag names and the parameter settings they quote. The full export never is. The model can be changed with `CLAUDE_MODEL`.

## What it checks

| Area | Examples |
|---|---|
| **Tracking plan** | Planned event never sent, name with a different case, missing parameters, undocumented events |
| **GA4 setup** | Invalid or reserved names, incomplete `purchase`, several measurement IDs, Universal Analytics leftovers |
| **Double counting** | Identical tags, or different tags sending the same event at the same time |
| **Data layer** | Generic tags that can send parameters left over from an earlier event |
| **Privacy** | Parameters that look like personal data, `_ga` cookie longer than 13 months |
| **Consent** | Marketing pixels with no consent check, returning visitors who may never be measured |
| **Container** | Tags without a trigger, broken references, unused or paused items |

It understands generic event tags: one GA4 tag using `{{Event}}`, with a trigger that lists the names in a regular expression.

Several rules come from bugs I found on my own site: [4 GA4 & GTM bugs I found while tracking my own portfolio](https://dev.to/yasmakia/4-ga4-gtm-bugs-i-found-while-tracking-my-own-portfolio-5d7m).

## Design choices

**Why not let the AI read the container?** A model can miss a duplicate or invent one. A rule can be tested.

**Why BM25 instead of embeddings?** The search queries come from the rules, not from users, so they already use the vocabulary of the notes. Keyword ranking needs no model download, no database and no API. For free-form questions, I use embeddings in my [GA4 & GTM RAG assistant](https://github.com/yasmakia/rag-ga4-tracking-assistant).

## Tests

```bash
pip install pytest
pytest
python evaluate.py   # does each rule find the right section of the notes?
```

The first result is the expected section for 26 rules out of 26. I wrote both the queries and the notes, so this protects against regressions. It isn't a measure of accuracy on unknown questions.

The AI step is tested with a fake client, including replies that invent findings or sources.

## Limits

- An export shows what is **configured**, not what is **sent**. Always confirm on the live site, in the `/g/collect` requests.
- It can't see gtag.js in the page code, consent defaults set outside GTM, or GA4 interface settings.
- Personal data is detected from names, not values. Expect false positives and misses.
- Web containers only.
- It helps you prepare a compliance review. It isn't legal advice.

## Project structure

```
audit.py            command line
app.py              Streamlit web app
auditor/
  container.py      reads the GTM export
  plan.py           reads the tracking plan
  rules.py          the 26 rules
  retrieval.py      finds the matching notes (BM25)
  explain.py        explanations by Claude, with checked citations
  report.py         Markdown report
knowledge_base/     short notes with links to official documentation
examples/           fictional container, plan and report
tests/
```

## Author

**Yasmine Makia**, Data Analyst: tracking, GA4/GTM, RAG & LLM · [yasminemakia.com](https://yasminemakia.com)

MIT License.
