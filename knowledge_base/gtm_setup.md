# Google Tag Manager setup

## Tags, triggers and variables
A tag sends data. A trigger defines when a tag fires, so a tag without a trigger never fires. A variable holds a value used by tags and triggers. If a variable is renamed or deleted, everything that uses it receives an empty value.
Source: https://support.google.com/tagmanager/answer/6103657

## Google tag and GA4 event tags
Set up one Google tag with the measurement ID of your GA4 data stream, then create a GA4 event tag for each custom event. A single generic event tag also works: its event name is the built-in Event variable, and its Custom Event trigger lists the event names to send. The measurement ID must match the data stream, otherwise the data goes to another property.
Source: https://support.google.com/tagmanager/answer/9442095

## Data layer variables and event parameters
The site pushes an object to the data layer, for example `{event: 'form_sent', form_name: 'contact'}`. A Custom Event trigger listens to the event name, and a Data Layer Variable reads `form_name` so the tag can send it as an event parameter. Nested keys use dots, as in `ecommerce.transaction_id`.
Source: https://developers.google.com/tag-platform/tag-manager/datalayer

## Stale parameters in the data layer
GTM merges each push into its data model and keeps every value until another push overwrites it. A generic event tag sends the same parameters for every event, so an event that doesn't set one of them can carry the old value of a previous event. Reset the parameters to `undefined` in each push. Values are cleared when a new page loads.
Source: https://developers.google.com/tag-platform/tag-manager/datalayer

## Duplicate events and double counting
Duplicate events happen when two tags send the same event on the same trigger, when a tag was copied and left in place, or when GA4 is installed both in the page code and in GTM. One user action is then counted several times, which inflates conversions.

## Tracking plan as the single source of truth
A tracking plan lists each event, when it happens and which parameters it carries. Events that are sent but undocumented are hard to interpret and nobody dares to remove them. Update the plan in the same change as the container.

## Container clean up
Unused triggers, unused variables and paused tags make a container harder to read and to review. Delete them regularly. Every published version is kept, so an item can be recovered from the version history.
