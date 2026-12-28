# Consent and privacy

## Consent checks on GTM tags
Google tags have built-in consent checks: they adapt to the visitor's choice. For other tags, use the additional consent checks in Advanced Settings > Consent Settings. "Not set" is the default and adds no check. "No additional consent required" records a decision. "Require additional consent for tag to fire" blocks the tag unless every listed consent type is granted at the moment it is triggered.
Source: https://support.google.com/tagmanager/answer/10718549

## Consent Initialization trigger
The Consent Initialization trigger fires before every other trigger, including Initialization. Keep it for tags that set or update consent, such as the cookie banner or the default consent state. Other tags should use Initialization or a later trigger.
Source: https://support.google.com/tagmanager/answer/10718549

## Returning visitors and stored consent
GTM checks required consent when the tag is triggered. If a custom banner restores the stored choice of a returning visitor after the Initialization trigger, the Google tag is blocked, and page-load triggers don't happen a second time. First visits look fine, so the problem is easy to miss. Push an event such as `consent_update` whenever consent becomes known, and fire the Google tag on it.
Source: https://dev.to/yasmakia/4-ga4-gtm-bugs-i-found-while-tracking-my-own-portfolio-5d7m

## Lifetime of the _ga cookie
The `_ga` cookie lasts 2 years by default. In France, the CNIL gives 13 months as the lifetime for audience measurement cookies that are exempt from consent, without automatic renewal at each visit. The lifetime can be changed in the GA4 interface or with `cookie_expires`, in seconds, on the Google tag. Settings made in GTM override the interface.
Source: https://support.google.com/analytics/answer/11397207
