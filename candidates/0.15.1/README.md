# Shafa AutoSeller 0.15.1 candidate

Windows overlay. This is a review branch. There is no stable release or permission to start publication from this package.

- Check all seller listing statuses and reconcile active IDs with the public grid before creating a new listing. Block duplicates and incomplete reads.
- Verify Avtorik's price, original image and individual quantities in the product page, including a final pre-submit check. Normalize WebP images and size aliases.
- Share quota checks, block a new reservation after an uncertain create, and record interrupted cycles. Support a dedicated Edge profile for opt-in restarts.
- No production database, private feeds, exports, login data or accounts in this overlay. Unchanged modules come from the installed desktop base.
- The offline tests use fixtures. They are not evidence of a successful new marketplace submission. Windows execution and live checks are release gates.

Package SHA-256 `c910587fc05fa5ca12a1563f6b6e7202db9f3342451c7d5802ff2b462fbfe7d8`.

Live markup check: seller titles are in individual card footers. Read those links and compare their labels with the matching cover images. An opt-in for the separate Edge profile does not enable sending.

Brand lookup uses the browser input, rechecks the option’s exact accessible name at click time, and verifies the committed selection. Prevents confusing delayed search suggestions with the saved brand. Test the change on Windows before any stable release.
