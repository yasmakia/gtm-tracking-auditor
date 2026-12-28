# Checking the live site

## Reading the collect hits
In the browser DevTools, open the Network tab and filter on `collect`. Each `/g/collect` request is a GA4 hit. The `en` parameter is the event name, `gcs` the consent state and `tt` the traffic type. This shows what Google really receives, while GTM only shows what is configured.
Source: https://dev.to/yasmakia/4-ga4-gtm-bugs-i-found-while-tracking-my-own-portfolio-5d7m

## Internal traffic
GA4 excludes internal traffic with a data filter on the `traffic_type` parameter, usually set to `internal`. In the hit, it appears as `tt=internal`. If `tt` is absent, the filter has nothing to match. An active exclude filter permanently removes the data, so use the Testing state first. A filter can take 24 to 36 hours to apply.
Source: https://support.google.com/analytics/answer/10104470

## Preview is not production
Preview mode shows what a version will do before it is published. After publishing, check the live site again, because a new container version isn't served to everyone at once.
