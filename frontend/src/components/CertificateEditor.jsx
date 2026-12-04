import React, { useEffect, useRef, useState } from 'react'
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Bold,
  CheckCircle2,
  Download,
  Eye,
  Loader2,
  Move,
  Save,
  Sparkles,
  X,
} from 'lucide-react'

const PRESET_COLORS = [
  '#1e293b',
  '#0f172a',
  '#1d4ed8',
  '#7c2d12',
  '#991b1b',
  '#065f46',
  '#b45309',
  '#ffffff',
]

export default function CertificateEditor({
  templatePreviewUrl,
  templateWidth,
  templateHeight,
  fonts,
  config,
  onChange,
  onSave,
  onTestPreview,
  onDownloadTestPdf,
  saving,
  testing,
  hasUnsavedChanges,
}) {
  const containerRef = useRef(null)
  const [renderedWidth, setRenderedWidth] = useState(800)
  const [sampleName, setSampleName] = useState('Arun Kumar')
  const [dragState, setDragState] = useState(null)
  const [testModalUrl, setTestModalUrl] = useState(null)

  const naturalW = Math.max(1, templateWidth || 1200)
  const naturalH = Math.max(1, templateHeight || 850)
  const scale = renderedWidth / naturalW

  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const updateSize = () => {
      if (el.clientWidth > 0) {
        setRenderedWidth(el.clientWidth)
      }
    }
    updateSize()
    const observer = new ResizeObserver(updateSize)
    observer.observe(el)
    return () => observer.disconnect()
  }, [templatePreviewUrl])

  useEffect(() => {
    return () => {
      if (testModalUrl) URL.revokeObjectURL(testModalUrl)
    }
  }, [testModalUrl])

  const clampPos = (x, y, boxW = config.name_box_width) => {
    const clampedW = Math.max(40, Math.min(naturalW, boxW))
    const clampedX = Math.max(0, Math.min(naturalW - 20, x))
    const clampedY = Math.max(0, Math.min(naturalH - 16, y))
    return {
      x: Math.round(clampedX * 10) / 10,
      y: Math.round(clampedY * 10) / 10,
      w: Math.round(clampedW * 10) / 10,
    }
  }

  const handleBoxPointerDown = (e, mode) => {
    e.preventDefault()
    e.stopPropagation()
    e.currentTarget.setPointerCapture(e.pointerId)
    setDragState({
      mode,
      startClientX: e.clientX,
      startClientY: e.clientY,
      origX: config.name_position_x,
      origY: config.name_position_y,
      origW: config.name_box_width,
    })
  }

  const handlePointerMove = (e) => {
    if (!dragState) return
    const dx = (e.clientX - dragState.startClientX) / scale
    const dy = (e.clientY - dragState.startClientY) / scale

    if (dragState.mode === 'move') {
      const next = clampPos(dragState.origX + dx, dragState.origY + dy)
      onChange({
        ...config,
        name_position_x: next.x,
        name_position_y: next.y,
      })
    } else if (dragState.mode === 'resize-right') {
      const maxAllow = naturalW - dragState.origX
      const nextW = Math.max(60, Math.min(maxAllow, dragState.origW + dx))
      onChange({
        ...config,
        name_box_width: Math.round(nextW * 10) / 10,
      })
    }
  }

  const handlePointerUp = () => {
    setDragState(null)
  }

  const handleCanvasClick = (e) => {
    if (dragState || !containerRef.current) return
    const rect = containerRef.current.getBoundingClientRect()
    const clickX = (e.clientX - rect.left) / scale
    const clickY = (e.clientY - rect.top) / scale
    // Center the name box horizontally around the click point and place top slightly above click
    const next = clampPos(
      clickX - config.name_box_width / 2,
      clickY - config.font_size * 0.6
    )
    onChange({
      ...config,
      name_position_x: next.x,
      name_position_y: next.y,
    })
  }

  const handleCenterHorizontally = () => {
    const centeredX = Math.max(0, (naturalW - config.name_box_width) / 2)
    onChange({
      ...config,
      name_position_x: Math.round(centeredX * 10) / 10,
    })
  }

  const handleRunTestPreview = async () => {
    const url = await onTestPreview(sampleName.trim() || 'Arun Kumar')
    if (url) {
      if (testModalUrl) URL.revokeObjectURL(testModalUrl)
      setTestModalUrl(url)
    }
  }

  if (!templatePreviewUrl) {
    return (
      <div className="rounded-2xl border-2 border-dashed border-slate-200 bg-slate-50/70 p-10 text-center">
        <Sparkles className="mx-auto mb-3 h-8 w-8 text-blue-500" />
        <h3 className="text-base font-semibold text-slate-800">
          Upload a Certificate Template to Open the Visual Editor
        </h3>
        <p className="mt-1 text-sm text-slate-500">
          Once you upload a PNG, JPG, JPEG, or PDF template above, you can drag and style the student name placement right here.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Interactive Canvas */}
        <div className="xl:col-span-8">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
              <Move className="h-3.5 w-3.5 text-blue-600" />
              Click anywhere on the certificate or drag the name box to position
            </span>
            <span>
              Original Dimensions: {naturalW} × {naturalH}
            </span>
          </div>

          <div
            ref={containerRef}
            onClick={handleCanvasClick}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            className="relative w-full select-none overflow-hidden rounded-xl border border-slate-300 bg-slate-100 shadow-inner"
            style={{ aspectRatio: `${naturalW} / ${naturalH}` }}
          >
            <img
              src={templatePreviewUrl}
              alt="Certificate template preview"
              draggable={false}
              className="pointer-events-none block h-full w-full object-contain"
            />

            {/* Draggable Name Bounding Box */}
            <div
              onPointerDown={(e) => handleBoxPointerDown(e, 'move')}
              onClick={(e) => e.stopPropagation()}
              style={{
                left: `${config.name_position_x * scale}px`,
                top: `${config.name_position_y * scale}px`,
                width: `${config.name_box_width * scale}px`,
                fontSize: `${config.font_size * scale}px`,
                fontFamily: `'${config.font_family}', serif`,
                fontWeight: config.font_weight === 'bold' ? 700 : 400,
                color: config.font_color,
                textAlign: config.text_alignment,
                lineHeight: 1.2,
              }}
              className="group absolute cursor-move rounded border-2 border-dashed border-blue-500 bg-blue-500/5 transition-colors hover:bg-blue-500/10"
            >
              <span className="pointer-events-none -top-5 left-0 hidden rounded bg-blue-600 px-1.5 py-0.5 text-[10px] font-sans font-medium text-white shadow group-hover:block absolute whitespace-nowrap">
                Drag to move
              </span>

              <div className="w-full overflow-hidden whitespace-nowrap">
                {sampleName || 'Student Name'}
              </div>

              {/* Right resize handle */}
              <div
                onPointerDown={(e) => handleBoxPointerDown(e, 'resize-right')}
                title="Drag to resize box width"
                className="absolute -right-2 top-1/2 h-6 w-3 -translate-y-1/2 cursor-ew-resize rounded-full border border-white bg-blue-600 shadow"
              />
            </div>
          </div>
        </div>

        {/* Typography & Position Controls */}
        <div className="space-y-4 rounded-xl border border-slate-200 bg-slate-50/70 p-4 xl:col-span-4">
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
              Sample Student Name
            </label>
            <input
              type="text"
              value={sampleName}
              onChange={(e) => setSampleName(e.target.value)}
              placeholder="e.g. Arun Kumar"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                X Position
              </label>
              <input
                type="number"
                min={0}
                max={naturalW}
                value={Math.round(config.name_position_x)}
                onChange={(e) =>
                  onChange({
                    ...config,
                    name_position_x: Math.max(0, Number(e.target.value) || 0),
                  })
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Y Position
              </label>
              <input
                type="number"
                min={0}
                max={naturalH}
                value={Math.round(config.name_position_y)}
                onChange={(e) =>
                  onChange({
                    ...config,
                    name_position_y: Math.max(0, Number(e.target.value) || 0),
                  })
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
              />
            </div>
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between">
              <label className="text-xs font-medium text-slate-600">
                Name Box Width ({Math.round(config.name_box_width)})
              </label>
              <button
                type="button"
                onClick={handleCenterHorizontally}
                className="text-xs font-medium text-blue-600 hover:text-blue-700"
              >
                Center on Page
              </button>
            </div>
            <input
              type="range"
              min={60}
              max={naturalW}
              value={Math.round(config.name_box_width)}
              onChange={(e) =>
                onChange({
                  ...config,
                  name_box_width: Number(e.target.value),
                })
              }
              className="w-full accent-blue-600"
            />
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between">
              <label className="text-xs font-medium text-slate-600">
                Font Size ({config.font_size})
              </label>
              <input
                type="number"
                min={8}
                max={250}
                value={config.font_size}
                onChange={(e) =>
                  onChange({
                    ...config,
                    font_size: Math.max(8, Math.min(250, Number(e.target.value) || 24)),
                  })
                }
                className="w-16 rounded border border-slate-300 bg-white px-2 py-0.5 text-right text-xs"
              />
            </div>
            <input
              type="range"
              min={12}
              max={180}
              value={config.font_size}
              onChange={(e) =>
                onChange({ ...config, font_size: Number(e.target.value) })
              }
              className="w-full accent-blue-600"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Font Family
            </label>
            <select
              value={config.font_family}
              onChange={(e) => onChange({ ...config, font_family: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            >
              {(fonts.length
                ? fonts
                : ['Playfair Display', 'PT Serif', 'Lora', 'Poppins', 'Lato', 'Open Sans', 'Great Vibes']
              ).map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Alignment
              </label>
              <div className="flex rounded-lg border border-slate-300 bg-white p-0.5">
                {[
                  { key: 'left', icon: AlignLeft, label: 'Left' },
                  { key: 'center', icon: AlignCenter, label: 'Center' },
                  { key: 'right', icon: AlignRight, label: 'Right' },
                ].map(({ key, icon: Icon, label }) => (
                  <button
                    key={key}
                    type="button"
                    title={label}
                    onClick={() => onChange({ ...config, text_alignment: key })}
                    className={`flex flex-1 items-center justify-center rounded-md py-1.5 transition ${
                      config.text_alignment === key
                        ? 'bg-blue-600 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Weight
              </label>
              <button
                type="button"
                onClick={() =>
                  onChange({
                    ...config,
                    font_weight: config.font_weight === 'bold' ? 'normal' : 'bold',
                  })
                }
                className={`flex w-full items-center justify-center gap-1.5 rounded-lg border py-1.5 text-sm font-medium transition ${
                  config.font_weight === 'bold'
                    ? 'border-blue-600 bg-blue-600 text-white'
                    : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
                }`}
              >
                <Bold className="h-4 w-4" />
                {config.font_weight === 'bold' ? 'Bold' : 'Regular'}
              </button>
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-600">
              Font Color
            </label>
            <div className="flex items-center gap-2">
              <input
                type="color"
                value={config.font_color}
                onChange={(e) => onChange({ ...config, font_color: e.target.value })}
                className="h-9 w-11 cursor-pointer rounded border border-slate-300 bg-white p-0.5"
              />
              <input
                type="text"
                value={config.font_color}
                onChange={(e) => {
                  const val = e.target.value
                  if (/^#[0-9a-fA-F]{0,6}$/.test(val)) {
                    onChange({ ...config, font_color: val })
                  }
                }}
                className="w-28 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs"
              />
              <div className="flex flex-wrap gap-1">
                {PRESET_COLORS.slice(0, 5).map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => onChange({ ...config, font_color: c })}
                    style={{ backgroundColor: c }}
                    className="h-5 w-5 rounded-full border border-slate-300"
                    title={c}
                  />
                ))}
              </div>
            </div>
          </div>

          <div className="space-y-2 border-t border-slate-200 pt-3">
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={testing}
                onClick={handleRunTestPreview}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-blue-200 bg-white px-3 py-2 text-xs font-semibold text-blue-700 shadow-sm hover:bg-blue-50 disabled:opacity-60"
              >
                {testing ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
                Test Certificate
              </button>

              <button
                type="button"
                disabled={testing}
                onClick={() => onDownloadTestPdf(sampleName.trim() || 'Arun Kumar')}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-100 disabled:opacity-60"
              >
                <Download className="h-4 w-4" />
                Test PDF
              </button>
            </div>

            <button
              type="button"
              disabled={saving}
              onClick={onSave}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-60"
            >
              {saving ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Save className="h-4 w-4" />
              )}
              Save & Publish Configuration
            </button>

            {hasUnsavedChanges && (
              <p className="text-center text-xs font-medium text-amber-600">
                You have unsaved placement/style changes.
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Rendered Test Certificate Modal */}
      {testModalUrl && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4 backdrop-blur-sm"
          onClick={() => setTestModalUrl(null)}
        >
          <div
            className="relative max-h-[92vh] w-full max-w-4xl overflow-auto rounded-2xl bg-white p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                <h4 className="text-base font-semibold text-slate-900">
                  Server-Rendered Certificate Preview ({sampleName})
                </h4>
              </div>
              <button
                type="button"
                onClick={() => setTestModalUrl(null)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <img
              src={testModalUrl}
              alt="Rendered test certificate"
              className="mx-auto max-h-[75vh] w-auto rounded-lg border border-slate-200 shadow"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => onDownloadTestPdf(sampleName.trim() || 'Arun Kumar')}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
              >
                <Download className="h-4 w-4" />
                Download Test PDF
              </button>
              <button
                type="button"
                onClick={() => setTestModalUrl(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
