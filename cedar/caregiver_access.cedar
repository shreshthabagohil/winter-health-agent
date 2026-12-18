// Cedar authorization policy (T2.3): who may see / receive which of a
// patient's triage alerts. TECHNICAL.md section 2 row 18 lists Cedar
// (AWS open source, organiser-listed) for exactly this job.
//
// Entities:
//   Caregiver::"<phone>"  -- the remote family member
//   Patient::"<phone>"    -- the at-risk person
//   Action::"ViewAlert" / "ReceiveAlert"
//
// A caregiver may act on a patient's alert only if a consented link exists
// (DynamoDB CAREGIVER#<phone> / LINK#<patient> item, written when the
// patient adds that caregiver -- see functions/common/data_layer.py
// put_caregiver_link / get_caregiver_link, schema seeded by
// functions/common/seed_data.py) AND that link's notify_prefs record has
// the alert's tier set true, e.g. {"amber": true, "red": true,
// "daily_summary": true}.
//
// This mirrors functions/escalation/cedar_authz.py's `is_authorized`
// exactly -- the two must be kept in sync; cedar_authz.py evaluates this
// exact policy file through the real `cedarpy` engine (PyPI, verified
// 2026-12-18 -- the earlier `cedar-policy` package checked on 2026-12-17
// was an unrelated empty stub; `cedarpy` is the real Cedar engine with
// working Python bindings).

permit (
    principal,
    action == Action::"ReceiveAlert",
    resource
)
when
{
    // consent: a CAREGIVER#/LINK# record ties this caregiver to this patient.
    // Parenthesized so the tier-gate OR cannot short-circuit past the
    // consent check -- without these parens, Cedar's && binds tighter than
    // ||, so a GREEN alert's daily_summary clause would authorize ANY
    // caregiver regardless of consent (found + fixed 2026-12-18).
    context.link.patient_phone == resource.patient_phone &&
    context.link.caregiver_phone == principal.phone &&
    (
        // tier gate: the link's notify_prefs must have this alert's tier set true
        (context.alert_tier == "amber" && context.link.notify_prefs.amber) ||
        (context.alert_tier == "green" && context.link.notify_prefs.daily_summary)
    )
};

// RED alerts are never silently dropped: even a caregiver link with
// notify_prefs.red == false (set by patient preference) must still receive
// a RED escalation -- a life-threatening event is never opt-out, mirroring
// the "rules tier can only ever be raised" invariant already enforced in
// the triage engine.
permit (
    principal,
    action == Action::"ReceiveAlert",
    resource
)
when
{
    context.link.patient_phone == resource.patient_phone &&
    context.link.caregiver_phone == principal.phone &&
    context.alert_tier == "red"
};
