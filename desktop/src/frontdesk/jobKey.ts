// The key a job is matched by, the same rule as the Front Desk server
// (VistaProgram src/frontdesk/job_link.py). Display only: the server decides.
// Case, runs of spaces and punctuation at the ends are forgiven; nothing else.
// "T-1001" and "T1001" stay different until a person says they are the same.

const EDGE = /^[\s.,;:'"\-_/#]+|[\s.,;:'"\-_/#]+$/g

export function keyPart(text: string | null | undefined): string {
  return (text ?? '').trim().replace(/\s+/g, ' ').toLowerCase().replace(EDGE, '')
}

export interface JobKey { customer_key: string; project_key: string; job_number_key: string }

export function jobKey(customer: string | null | undefined, project: string | null | undefined,
  jobNumber: string | null | undefined): JobKey {
  return { customer_key: keyPart(customer), project_key: keyPart(project), job_number_key: keyPart(jobNumber) }
}
