# Analyst dashboard

## Demo Mode

Add `?demo=1` before the hash route to open a populated demo, for example
`/?demo=1#/dashboard`. It includes fictional devices, alerts, query reports,
remediation outcomes, and AI costs. You can try review decisions, device settings,
and query edits in the browser. Those changes stay in the tab and reset when you
reload the page.

Open **Devices** and select a hostname to see its **Activity**. The list starts with
the newest record. Click a column header to sort, or narrow the list by type, time
window, or search. Open a row to see the evidence and close its details to return to
the same list. Use **Client Settings** to manage the installed client's monitoring
and queries. Use **Platform Settings** to manage Discord notifications across devices.

**Last Client Contact** is the latest time Boombox heard from the client. Asking for
work and submitting a report can both update it. Device Activity lists recorded
events, so routine contacts do not appear as separate rows.

| Activity | When to use it | What to look for |
| --- | --- | --- |
| Query Report Received | Checking what a device reported around the time of an alert | Inspect errors, successful empty results, returned rows, or source JSON. |
| Change Observed | Checking what differed between two observations | Open the source reports and compare the fields. “First observed” means first seen in the available snapshots. |
| Fix Events | Tracing what happened after a fix was proposed | Follow the recorded proposal, approval or denial, script delivery, and reported run result. Open the run details for its exit code and output when available. |

## Analyst workflow

- **Dashboard** gives a fleet overview. Use **Devices** to look up the affected
  hostname, check its health and last client contact, and open its history.
- **Review** is the fleet decision queue. Read the evidence and proposed script
  before approving. Approval queues the script for the device to pick up.
- **Fix History** shows decisions and run status across devices. Open a fix and
  choose **View Device Activity** to see its latest recorded step in context. A fix
  marked **Not Queued** was never made available for the client to pick up.
- **Activity** shows live remediation records when the API provides them. Query
  reports and observed changes currently use Demo Mode fixtures. Use separate
  query evidence to verify whether a successful script resolved the issue.

## Connecting real data

- Query history needs a device-scoped, paginated report list and a report detail read
  under operator access. Fetch the full payload only when someone opens a report.
- Change detection needs comparable successful reports for the same device and query.
  Verify query revision where available and show uncertainty where comparison is unsafe.
- Remediation uses the optional execution fields from the existing list and detail
  contract. Endpoint clients need to submit results before actual runs can appear.
  An exit code describes a run outcome. A separate observation verifies whether the issue cleared.

Design references include [Defender device timelines](https://learn.microsoft.com/en-us/defender-endpoint/investigate-machines),
[Defender Action Center](https://learn.microsoft.com/en-us/defender-endpoint/auto-investigation-action-center),
and [Elastic Osquery results](https://www.elastic.co/docs/solutions/security/investigate/examine-osquery-results).
