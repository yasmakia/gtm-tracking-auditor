# GA4 events

## Event naming rules
GA4 event names are case sensitive: `my_event` and `My_Event` are two different events. A name must start with a letter and can contain only letters, numbers and underscores, without spaces. Snake_case is the usual convention.
Source: https://support.google.com/analytics/answer/13316687

## Reserved event names
Some names are reserved for events that GA4 collects itself, such as `click`, `file_download`, `first_visit`, `form_start`, `form_submit`, `scroll`, `session_start`, `user_engagement`, `video_start` and `view_search_results`. Using a reserved name for your own event triggers an error in Analytics.
Source: https://support.google.com/analytics/answer/13316687

## Collection limits
An event name can have up to 40 characters and an event up to 25 parameters. A parameter name is limited to 40 characters and its value to 100. Web data streams have no limit on the number of distinct event names. The 500 limit applies to app streams.
Source: https://support.google.com/analytics/answer/9267744

## Enhanced measurement
Enhanced measurement collects events such as `scroll`, `click` for outbound links, `file_download`, `video_start`, `view_search_results` and `form_start` without a GTM tag. It is turned on or off in the settings of the web data stream, so a GTM export doesn't show it.
Source: https://support.google.com/analytics/answer/9216061

## Purchase event and ecommerce parameters
A `purchase` event needs `transaction_id`, `value`, `currency` and `items`. The `currency` is required when `value` is set, otherwise revenue isn't calculated. GA4 uses `transaction_id` to ignore a purchase that is sent twice. Never send an empty one: GA4 would treat all purchases with an empty ID as duplicates.
Source: https://support.google.com/analytics/answer/12313109

## Personally identifiable information
Google's policies forbid sending personally identifiable information (PII) to Analytics, such as email addresses, personal mobile phone numbers or social security numbers. Check event parameters, custom dimensions, page URLs and titles, search terms and the User ID.
Source: https://support.google.com/analytics/answer/6366371

## Universal Analytics is over
Standard Universal Analytics properties stopped processing data on July 1, 2023. Remaining Universal Analytics tags in a container do nothing useful and can be deleted.
Source: https://support.google.com/analytics/answer/11583528
