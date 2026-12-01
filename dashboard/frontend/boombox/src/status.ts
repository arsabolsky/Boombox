/**
 * An approved fix stays "approved" until its client polls for it, then becomes
 * "executed" (the server marks it as it hands it out). Both mean a reviewer
 * approved it, so everything that counts approvals uses these helpers.
 */
export const isApproved = (r: { status: string }) => r.status === 'approved' || r.status === 'executed'

/** Approved (including executed) or denied: no longer waiting for review. */
export const isReviewed = (r: { status: string }) => isApproved(r) || r.status === 'denied'
