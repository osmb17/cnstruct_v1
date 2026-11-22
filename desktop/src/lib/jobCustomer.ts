// Customer and ship-to are remembered per job (Project + Job #) in this
// browser, so the second export of a job does not ask for them again. One
// place for the key: the job PDF export and the Bar Entry hand-off read the
// same values. A convenience only: everything works when storage is not there.

export interface JobCustomer { customer: string; shipTo: string }

const customerKey = (project: string, jobNumber: string) => `cnstruct.jobCustomer:${project}|${jobNumber}`

export function recallCustomer(project: string, jobNumber: string): JobCustomer {
  try {
    const v = JSON.parse(localStorage.getItem(customerKey(project, jobNumber)) ?? 'null')
    return { customer: typeof v?.customer === 'string' ? v.customer : '', shipTo: typeof v?.shipTo === 'string' ? v.shipTo : '' }
  } catch { return { customer: '', shipTo: '' } }
}

export function rememberCustomer(project: string, jobNumber: string, who: JobCustomer): void {
  try { localStorage.setItem(customerKey(project, jobNumber), JSON.stringify(who)) } catch { /* not kept */ }
}
