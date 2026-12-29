# GTM audit: `demo-shop.example` (GTM-DEMO123)

9 tags · 5 triggers · 4 variables

🔴 9 high · 🟠 5 medium · 🟡 5 low

## 🔴 High

### Event name differs from the plan: `Newsletter_Signup` instead of `newsletter_signup`

GA4 event names are case sensitive, so these are two different events. Reports built on the planned name stay empty.

**Fix:** Rename the event to `newsletter_signup` in the container (and in the data layer if needed).

- `GA4 - Newsletter`

Source: [Event naming rules](https://support.google.com/analytics/answer/13316687) — rule `plan-name-mismatch`

### 1 planned event(s) not sent by any active tag

No active GA4 event tag in this container can send these events. They only reach GA4 if something outside GTM sends them, such as gtag.js in the page code.

**Fix:** If nothing else sends them, add a GA4 event tag, or add the names to the trigger of your generic event tag.

- `add_to_cart`

Source: [Google tag and GA4 event tags](https://support.google.com/tagmanager/answer/9442095) — rule `plan-event-missing`

### `purchase` is missing required ecommerce data

Without `transaction_id`, purchases can be counted twice. Without `currency`, revenue isn't calculated.

**Fix:** Tick "Send Ecommerce data" on the tag (source: Data Layer), or map each parameter.

- `GA4 - Purchase: transaction_id, items`

Source: [Purchase event and ecommerce parameters](https://support.google.com/analytics/answer/12313109) — rule `purchase-incomplete`

### 1 parameter(s) look like personal data

Google forbids sending personally identifiable information to Analytics. This check reads names only, so confirm with the real values.

**Fix:** Remove the parameter, or replace it with something that doesn't identify a person.

- `GA4 - Newsletter: user_email = {{DLV - email}}`

Source: [Personally identifiable information](https://support.google.com/analytics/answer/6366371) — rule `possible-pii`

### `generate_lead` is sent by 2 tags at the same time

One user action creates several events, which inflates your numbers.

**Fix:** Keep a single tag for this event.

- `GA4 - Lead`
- `GA4 - Generic events`

Source: Duplicate events and double counting (`knowledge_base/gtm_setup.md`) — rule `duplicate-event`

### 1 marketing tag(s) with no consent check in GTM

These tags don't follow Consent Mode by themselves. Unless a trigger or your banner blocks them, they run before the visitor has agreed.

**Fix:** In Advanced Settings > Consent Settings, require the right consent type (often `ad_storage`).

- `Meta Pixel - PageView (Meta Pixel)`

Source: [Consent checks on GTM tags](https://support.google.com/tagmanager/answer/10718549) — rule `vendor-without-consent`

### Returning visitors may never be measured

The Google tag requires consent but only fires on page load. If the banner restores a stored choice after that moment, the tag is blocked and doesn't fire again on the page.

**Fix:** Also fire the tag on an event pushed when consent becomes known, for example `consent_update`. Then test a return visit.

- `Google tag`

Source: [Returning visitors and stored consent](https://dev.to/yasmakia/4-ga4-gtm-bugs-i-found-while-tracking-my-own-portfolio-5d7m) — rule `returning-visitors-at-risk`

### 1 tag(s) without a trigger

They never fire, so whatever they should measure is missing.

**Fix:** Add a trigger, or delete them.

- `GA4 - Video`

Source: [Tags, triggers and variables](https://support.google.com/tagmanager/answer/6103657) — rule `tag-without-trigger`

### 2 reference(s) to something that doesn't exist

The variable or trigger was renamed, deleted or never enabled, so the value will be empty.

**Fix:** Fix the name, or enable the built-in variable.

- `tag GA4 - Generic events: {{DLV - form_name}}`
- `tag GA4 - Lead: {{DLV - form_name}}`

Source: [Tags, triggers and variables](https://support.google.com/tagmanager/answer/6103657) — rule `broken-reference`

## 🟠 Medium

### 1 event(s) sent but not documented in the plan

Nobody can tell from the plan what these events mean or whether they are still needed.

**Fix:** Add them to the tracking plan, or remove them from the container.

- `quiz_done`

Source: Tracking plan as the single source of truth (`knowledge_base/gtm_setup.md`) — rule `event-not-in-plan`

### `cta_click` is sent without all its planned parameters

The event will arrive in GA4, but these details will be empty.

**Fix:** Add the parameters to the tag, using Data Layer Variables for the values.

- `GA4 - Generic events: cta_location`

Source: [Data layer variables and event parameters](https://developers.google.com/tag-platform/tag-manager/datalayer) — rule `plan-parameter-missing`

### 1 Universal Analytics tag(s)

Universal Analytics no longer processes data. These tags only add weight.

**Fix:** Delete them.

- `UA - Pageview`

Source: [Universal Analytics is over](https://support.google.com/analytics/answer/11583528) — rule `legacy-universal-analytics`

### One tag for several events: check for stale parameters

GTM keeps data layer values until something overwrites them. If an event doesn't set all these parameters, it can leave with values from an earlier event. The export can't show how the page pushes its events, so this is a point to verify.

**Fix:** In the page code, reset every parameter to `undefined` in each push. Then trigger two different events in a row and read the second /g/collect hit.

- `GA4 - Generic events: cta_name`

Source: [Stale parameters in the data layer](https://developers.google.com/tag-platform/tag-manager/datalayer) — rule `stale-parameters`

### 1 tag(s) with consent settings never reviewed

Their consent status is still "Not set", so nobody has recorded whether they need consent.

**Fix:** Choose "Require additional consent" or "No additional consent required" for each one.

- `Chat widget`

Source: [Consent checks on GTM tags](https://support.google.com/tagmanager/answer/10718549) — rule `consent-not-reviewed`

## 🟡 Low

### 1 planned event(s) depend on enhanced measurement

They are not sent by a tag. They exist only if enhanced measurement is on in GA4, which a GTM export doesn't show.

**Fix:** Check Admin > Data streams > Enhanced measurement in GA4.

- `file_download`

Source: [Enhanced measurement](https://support.google.com/analytics/answer/9216061) — rule `plan-event-automatic`

### Analytics cookie lifetime not set in GTM

The `_ga` cookie lasts 2 years by default, unless it was changed in the GA4 interface.

**Fix:** If you follow the CNIL's 13 months, set `cookie_expires` to 34128000 on the Google tag.

- `Google tag`

Source: [Lifetime of the _ga cookie](https://support.google.com/analytics/answer/11397207) — rule `cookie-default-lifetime`

### `traffic_type` is set in the tag configuration

Being configured in GTM doesn't prove it is sent. If it isn't, your own visits stay in the reports.

**Fix:** Look for `tt=internal` in the /g/collect hits from your own browser.

- `Google tag`

Source: [Internal traffic](https://support.google.com/analytics/answer/10104470) — rule `internal-traffic-unverified`

### 1 unused trigger(s) or variable(s)

They don't break anything, but they make the container harder to understand.

**Fix:** Delete them after checking that nobody plans to use them.

- `trigger CE - old popup`

Source: Container clean up (`knowledge_base/gtm_setup.md`) — rule `unused-item`

### 1 paused tag(s)

Paused tags send nothing.

**Fix:** Turn them back on or delete them.

- `UA - Pageview`

Source: Container clean up (`knowledge_base/gtm_setup.md`) — rule `paused-tag`
