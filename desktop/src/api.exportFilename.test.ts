import { describe, expect, it } from 'vitest'
import { exportFilename } from './api'

// Same rule as api/main.py _safe_filename; the server's Content-Disposition
// normally wins, this is the fallback when the header is not readable.
describe('exportFilename', () => {
  it('leads with Job # and Unit', () => {
    expect(exportFilename('G2 Inlet', 'pdf', { 'Job #': '1679817', Unit: 'Unit 3' }))
      .toBe('1679817_Unit_3_G2_Inlet.pdf')
  })

  it('drops an empty Unit or Job #', () => {
    expect(exportFilename('G2 Inlet', 'pdf', { 'Job #': '1679817', Unit: '' })).toBe('1679817_G2_Inlet.pdf')
    expect(exportFilename('G2 Inlet', 'xlsx', { Unit: 'G2-1' })).toBe('G2-1_G2_Inlet.xlsx')
  })

  it('keeps the old name when neither is given', () => {
    expect(exportFilename('G2 Inlet', 'csv', {})).toBe('G2_Inlet_barlist.csv')
  })

  it('names the aSa release as xml', () => {
    expect(exportFilename('G2 Inlet', 'xml-asa', { 'Job #': 'SM3274' })).toBe('SM3274_G2_Inlet_asa_release.xml')
  })

  it('strips characters that cannot sit in a filename', () => {
    expect(exportFilename('G2 Inlet', 'pdf', { 'Job #': '12/34"', Unit: 'A\\B' })).toBe('12_34_A_B_G2_Inlet.pdf')
  })
})
