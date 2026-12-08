export function prepareDraftFields(observation, existing) {
  const absent = observation.absent ?? existing?.absent ?? false;
  const inheritedCount = existing?.absent === absent ? existing.count : null;
  return {
    symptom: observation.symptom,
    day: observation.day ?? existing?.day ?? null,
    time: observation.time ?? existing?.time ?? null,
    count: absent ? 0 : observation.count ?? inheritedCount ?? null,
    absent,
    detail: observation.detail ?? existing?.detail ?? null,
    swallowed_at_unknown: observation.swallowed_at_unknown || Boolean(existing?.swallowed_at_unknown),
  };
}

export function commitApprovedDraft({ proposal, values, previewRecords, latestRecords, newId, now }) {
  const fields = proposal.observation;
  const correction = proposal.action === "correct";
  const prior = previewRecords.find(record => record.id === values.targetId);
  const current = latestRecords.find(record => record.id === values.targetId);
  if (correction && (!proposal.target_ids.includes(values.targetId) || !current || prior?.revision !== current.revision)) {
    throw new Error("That record changed since preview. Preview the observation again.");
  }
  if (!correction && latestRecords.length >= 200) throw new Error("This timeline has reached 200 records.");

  const day = values.day || (correction && !fields.day ? current.day : null);
  const time = values.time || (correction && !fields.time ? current.time : null);
  const stored = {
    ...fields, symptom: values.symptom, day, time, count: values.count, absent: values.absent,
    source: current?.source ?? fields.source,
    detail: fields.detail || current?.detail || null,
    swallowed_at_unknown: fields.swallowed_at_unknown || Boolean(current?.swallowed_at_unknown),
    id: correction ? current.id : newId(),
    revision: correction ? current.revision + 1 : 1,
    saved_at: now,
  };
  return correction
    ? latestRecords.map(record => record.id === current.id ? stored : record)
    : [...latestRecords, stored];
}
