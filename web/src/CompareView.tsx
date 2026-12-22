import React, { useState } from 'react'

import { type Mode } from './shared'
import { DatasetToggle } from './PulseView'
import { EiaCompare } from './EiaCompare'
import { EmberCompare } from './EmberCompare'
export function Compare({ mode }: { mode: Mode }) {
  const [global, setGlobal] = useState(false)
  return (
    <>
      <DatasetToggle global={global} setGlobal={setGlobal} mode={mode} />
      {global ? <EmberCompare mode={mode} /> : <EiaCompare mode={mode} />}
    </>
  )
}
