# Analyst dashboard

## Demo Mode

Add `?demo=1` before the hash route to open a populated demo, for example
`/?demo=1#/dashboard`. It includes fictional devices, alerts, remediation outcomes, and AI costs. Query history and change comparisons use the live dashboard. You can try review decisions, device settings,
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
- **Activity** shows live query reports, observed changes, and remediation events for the
  selected device. Use the Query filter to find reports and changes for one query. Open
  a change to compare the two recorded results. Use query evidence to verify whether a
  successful script resolved the issue.

## Tracking live query changes

Client Settings lets you turn on **Track Result Changes** for a query. New custom
queries track changes by default. The first successful report after a query edit
becomes a new baseline. Failed queries do not replace the last successful baseline.

Enter **Match Rows by Column** to identify the same row across reports, such as
`path` for a file query. If the column is blank, missing, or duplicated, Boombox
compares the full rows and shows additions and removals. Reordering identical rows
does not create a change. This comparison runs independently of AI triage.

Earlier stored reports can be opened in Activity. Change tracking starts when the updated
server receives a query report with a known query revision. For live remediation outcomes,
the endpoint client also needs to submit its run result.

Design references include [Defender device timelines](https://learn.microsoft.com/en-us/defender-endpoint/investigate-machines),
[Defender Action Center](https://learn.microsoft.com/en-us/defender-endpoint/auto-investigation-action-center),
and [Elastic Osquery results](https://www.elastic.co/docs/solutions/security/investigate/examine-osquery-results).
