import { useState, useRef } from 'react'
import { Sparkles, ArrowRight, Lightbulb, X, AlertCircle, Loader2 } from 'lucide-react'
import { promptSuggestions } from '../../data/mockData.js'
import { MIN_PROMPT_LENGTH, MAX_PROMPT_LENGTH, OutputFormat } from '../../services/generationService.js'
import { resolveAssetThumbnailInfo } from '../../utils/assetThumbnails.js'
import './PromptInput.css'

const MAX_CHARS = MAX_PROMPT_LENGTH
const MIN_CHARS = MIN_PROMPT_LENGTH

function PromptInput({ onGenerate, isProcessing = false, defaultFormat = 'glb' }) {
  const [prompt, setPrompt] = useState('')
  const [outputFormat, setOutputFormat] = useState(
    defaultFormat === OutputFormat.OBJ ? OutputFormat.GLB : defaultFormat || OutputFormat.GLB
  )
  const [isFocused, setIsFocused] = useState(false)
  const [validationError, setValidationError] = useState('')
  const textareaRef = useRef(null)

  const charCount = prompt.length
  const isOverLimit = charCount > MAX_CHARS
  const isTooShort = prompt.trim().length > 0 && prompt.trim().length < MIN_CHARS
  const isNearLimit = charCount >= MAX_CHARS * 0.9 && !isOverLimit

  function validate() {
    const trimmed = prompt.trim()
    if (!trimmed) {
      setValidationError('Please enter a description for the 3D model you want to generate.')
      return false
    }
    if (trimmed.length < MIN_CHARS) {
      setValidationError(`Prompt is too brief. Please enter at least ${MIN_CHARS} characters.`)
      return false
    }
    if (trimmed.length > MAX_CHARS) {
      setValidationError(`Prompt exceeds maximum character limit of ${MAX_CHARS} characters.`)
      return false
    }
    setValidationError('')
    return true
  }

  function handleGenerate() {
    if (isProcessing) return
    if (!validate()) {
      textareaRef.current?.focus()
      return
    }
    if (onGenerate) {
      onGenerate(prompt.trim(), outputFormat)
    }
  }

  function handleClear() {
    setPrompt('')
    setValidationError('')
    textareaRef.current?.focus()
  }

  function handleSuggestionClick(suggestion) {
    setPrompt(suggestion)
    setValidationError('')
    textareaRef.current?.focus()
  }

  function handleKeyDown(e) {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault()
      handleGenerate()
    }
  }

  return (
    <div className="prompt-section">
      <div
        className={`prompt-box ${isFocused ? 'prompt-box-focused' : ''} ${
          validationError ? 'prompt-box-error' : ''
        }`}
      >
        {/* Top gradient glow */}
        <div className="prompt-glow" aria-hidden="true" />

        <div className="prompt-box-inner">
          <Sparkles size={18} className="prompt-sparkle-icon" />
          <textarea
            ref={textareaRef}
            className="prompt-textarea"
            placeholder="Describe the 3D model you want to create (e.g. materials, shape, lighting, details)…"
            value={prompt}
            onChange={(e) => {
              setPrompt(e.target.value)
              if (validationError) setValidationError('')
            }}
            onFocus={() => setIsFocused(true)}
            onBlur={() => setIsFocused(false)}
            onKeyDown={handleKeyDown}
            maxLength={MAX_CHARS + 50}
            rows={4}
            disabled={isProcessing}
            aria-label="3D model description prompt"
            aria-invalid={!!validationError}
            aria-describedby={validationError ? 'prompt-error-msg' : undefined}
          />
          {prompt.length > 0 && !isProcessing && (
            <button
              type="button"
              className="prompt-clear-btn"
              onClick={handleClear}
              title="Clear prompt text"
              aria-label="Clear prompt"
            >
              <X size={15} />
            </button>
          )}
        </div>

        {/* Validation message row */}
        {validationError && (
          <div className="prompt-error-banner" id="prompt-error-msg" role="alert">
            <AlertCircle size={14} />
            <span>{validationError}</span>
          </div>
        )}

        <div className="prompt-footer">
          <div className="prompt-footer-left">
            <span
              className={`prompt-char-count ${
                isOverLimit
                  ? 'prompt-char-over'
                  : isNearLimit
                  ? 'prompt-char-warning'
                  : ''
              }`}
            >
              {charCount} / {MAX_CHARS}
            </span>
            {isTooShort && (
              <span className="prompt-char-note">
                Min {MIN_CHARS} chars
              </span>
            )}
            <span className="prompt-hint">
              <kbd>Ctrl</kbd> + <kbd>Enter</kbd> to generate
            </span>
          </div>

          {/* Target 3D Output Format Selection */}
          <div className="prompt-footer-right">
            <div className="prompt-format-toggle" role="group" aria-label="3D Output Format">
              <span className="prompt-format-label">Format:</span>
              <button
                type="button"
                className={`prompt-format-btn ${outputFormat === OutputFormat.GLB ? 'format-btn-active' : ''}`}
                onClick={() => setOutputFormat(OutputFormat.GLB)}
                disabled={isProcessing}
                title="Target GLTF/GLB (Production textured 3D asset - Supported)"
                aria-pressed={outputFormat === OutputFormat.GLB}
              >
                GLB
              </button>
              <button
                type="button"
                className="prompt-format-btn format-btn-disabled"
                disabled
                title="OBJ format generation is currently not supported by the pipeline. GLB is the active generation format."
                aria-label="OBJ format (unsupported by pipeline)"
              >
                OBJ
                <span className="format-unavailable-tag">Pending</span>
              </button>
            </div>

            <button
              type="button"
              className={`btn btn-primary btn-lg prompt-generate-btn ${
                isProcessing ? 'prompt-btn-loading' : ''
              }`}
              onClick={handleGenerate}
              disabled={isProcessing || isOverLimit}
              aria-label="Generate 3D model"
            >
            {isProcessing ? (
              <>
                <Loader2 size={16} className="spin-icon" />
                <span>Generating…</span>
              </>
            ) : (
              <>
                <Sparkles size={16} />
                <span>Generate 3D</span>
                <ArrowRight size={16} />
              </>
            )}
          </button>
        </div>
      </div>
    </div>

      {/* ── Selectable Prompt Suggestions (Day 2 Task 3) ── */}
      <div className="prompt-suggestions">
        <span className="prompt-suggestions-label">
          <Lightbulb size={13} />
          Select an example:
        </span>
        <div className="prompt-suggestions-list" role="list">
          {promptSuggestions.map((suggestion, index) => {
            const thumb = resolveAssetThumbnailInfo({ prompt: suggestion })
            return (
              <button
                key={index}
                type="button"
                className="prompt-suggestion-chip"
                onClick={() => handleSuggestionClick(suggestion)}
                disabled={isProcessing}
                title={`Use prompt: "${suggestion}"`}
                role="listitem"
              >
                <img
                  src={thumb.imageUrl}
                  alt=""
                  className="prompt-suggestion-thumb"
                  loading="lazy"
                  aria-hidden="true"
                  onError={(e) => {
                    if (e.currentTarget.dataset.fallbackApplied === 'true') return
                    e.currentTarget.dataset.fallbackApplied = 'true'
                    e.currentTarget.src = thumb.fallbackDataUri
                  }}
                />
                <span>{suggestion}</span>
              </button>
            )
          })}
        </div>
      </div>
    </div>
  )
}

export default PromptInput
