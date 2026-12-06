import { useState } from 'react'
import { Link } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import { API_BASE_URL } from '../api'
import Sidebar from '../components/Sidebar'
import '../App.css'

const stateDistricts = {
  Bihar: [
    'Araria', 'Arwal', 'Aurangabad', 'Banka', 'Begusarai',
    'Bhagalpur', 'Bhojpur', 'Buxar', 'Darbhanga',
    'East Champaran', 'Gaya', 'Gopalganj', 'Jamui',
    'Jehanabad', 'Kaimur', 'Katihar', 'Khagaria',
    'Kishanganj', 'Lakhisarai', 'Madhepura', 'Madhubani',
    'Munger', 'Muzaffarpur', 'Nalanda', 'Nawada',
    'Patna', 'Purnia', 'Rohtas', 'Saharsa', 'Samastipur',
    'Saran', 'Sheikhpura', 'Sheohar', 'Sitamarhi', 'Siwan',
    'Supaul', 'Vaishali', 'West Champaran',
  ],
  'Uttar Pradesh': [
    'Agra', 'Aligarh', 'Ayodhya', 'Bareilly', 'Ghaziabad',
    'Gorakhpur', 'Kanpur Nagar', 'Lucknow', 'Mathura',
    'Meerut', 'Prayagraj', 'Varanasi', 'Gautam Buddha Nagar',
  ],
  'West Bengal': [
    'Bankura', 'Darjeeling', 'Hooghly', 'Howrah',
    'Jalpaiguri', 'Kolkata', 'Malda', 'Murshidabad',
    'Nadia', 'North 24 Parganas', 'South 24 Parganas',
  ],
  Jharkhand: [
    'Bokaro', 'Deoghar', 'Dhanbad', 'East Singhbhum',
    'Giridih', 'Hazaribagh', 'Ranchi', 'West Singhbhum',
  ],
  Delhi: [
    'Central Delhi', 'East Delhi', 'New Delhi', 'North Delhi',
    'North East Delhi', 'North West Delhi', 'Shahdara',
    'South Delhi', 'South East Delhi', 'South West Delhi',
    'West Delhi',
  ],
}

const issueTypes = [
  { value: 'leaking_tap', label: 'Leaking public tap' },
  { value: 'broken_handpump', label: 'Broken handpump' },
  { value: 'water_supply', label: 'Water supply problem' },
  { value: 'overflowing_tank', label: 'Overflowing water tank' },
  { value: 'contamination', label: 'Possible water contamination' },
  { value: 'other', label: 'Other water problem' },
]

function formatReceiptDate(value) {
  const date = value ? new Date(value) : null
  if (!date || Number.isNaN(date.getTime())) return 'Date unavailable'

  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'long',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZoneName: 'short',
  }).format(date)
}

function ReportPage() {
  const [issueType, setIssueType] = useState('leaking_tap')
  const [state, setState] = useState('')
  const [district, setDistrict] = useState('')
  const [area, setArea] = useState('')
  const [description, setDescription] = useState('')
  const [reporterName, setReporterName] = useState('')
  const [reporterEmail, setReporterEmail] = useState('')
  const [verificationCode, setVerificationCode] = useState('')
  const [emailVerificationToken, setEmailVerificationToken] = useState('')
  const [verificationSent, setVerificationSent] = useState(false)
  const [verificationLoading, setVerificationLoading] = useState(false)
  const [geoLocation, setGeoLocation] = useState(null)
  const [locationLoading, setLocationLoading] = useState(false)
  const [locationMessage, setLocationMessage] = useState('')

  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [aiLoading, setAiLoading] = useState(false)
  const [aiResult, setAiResult] = useState(null)
  const [error, setError] = useState('')

  const availableDistricts = stateDistricts[state] || []

  function handleStateChange(event) {
    setState(event.target.value)
    setDistrict('')
    setError('')
    setAiResult(null)
  }

  async function handleAnalyze() {
    if (!state || !district || !area.trim() || !description.trim()) {
      setError(
        'Please select state and district and fill in the area and description before analysis.'
      )
      return
    }

    setError('')
    setAiResult(null)
    setAiLoading(true)

    try {
      const response = await fetch(`${API_BASE_URL}/ai/analyze`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          issue_type: issueType,
          state,
          district,
          area: area.trim(),
          description: description.trim(),
        }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Could not complete AI analysis.')
      }

      setAiResult(data)
    } catch (err) {
      setError(
        err.message || 'AI service unavailable. Please check backend.'
      )
    } finally {
      setAiLoading(false)
    }
  }

  async function handleSendVerification() {
    if (!reporterEmail.trim()) {
      setError('Enter your email address before requesting a verification code.')
      return
    }

    setError('')
    setVerificationLoading(true)
    setEmailVerificationToken('')
    setVerificationSent(false)
    try {
      const response = await fetch(`${API_BASE_URL}/email-verifications`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: reporterEmail.trim() }),
      })
      const data = await response.json()
      if (!response.ok) {
        throw new Error(data.detail || 'Could not send an email verification code.')
      }
      setVerificationSent(true)
    } catch (err) {
      setError(err.message || 'Could not send a verification code.')
    } finally {
      setVerificationLoading(false)
    }
  }

  async function handleVerifyEmail() {
    setError('')
    setVerificationLoading(true)
    try {
      const response = await fetch(`${API_BASE_URL}/email-verifications/confirm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: reporterEmail.trim(),
          code: verificationCode.trim(),
        }),
      })
      const data = await response.json()
      if (!response.ok) {
        throw new Error(data.detail || 'Could not verify this email address.')
      }
      setEmailVerificationToken(data.verification_token)
      setVerificationCode('')
    } catch (err) {
      setError(err.message || 'Could not verify this email address.')
    } finally {
      setVerificationLoading(false)
    }
  }

  function handleGetLocation() {
    if (!navigator.geolocation) {
      setLocationMessage('Device location is unavailable in this browser.')
      return
    }

    setLocationLoading(true)
    setLocationMessage('')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setGeoLocation({
          latitude: coords.latitude,
          longitude: coords.longitude,
          accuracy: coords.accuracy,
        })
        setLocationMessage('Approximate device location added to this report.')
        setLocationLoading(false)
      },
      (geoError) => {
        setLocationMessage(
          geoError.code === geoError.PERMISSION_DENIED
            ? 'Location permission was denied. You can still submit an area and district.'
            : 'Could not detect your location. You can still submit an area and district.'
        )
        setLocationLoading(false)
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
    )
  }

  async function handleSubmit(event) {
    event.preventDefault()

    if (!area.trim() || !description.trim()) {
      setError('Please provide both the area and problem description.')
      return
    }
    if (!emailVerificationToken) {
      setError('Verify your email address before submitting your report.')
      return
    }

    setLoading(true)
    setError('')
    setResult(null)

    try {
      const response = await fetch(`${API_BASE_URL}/reports`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          issue_type: issueType,
          state: state || null,
          district: district || null,
          area: area.trim(),
          description: description.trim(),
          reporter_name: reporterName.trim() || null,
          reporter_email: reporterEmail.trim(),
          email_verification_token: emailVerificationToken,
          latitude: geoLocation?.latitude ?? null,
          longitude: geoLocation?.longitude ?? null,
          location_accuracy_meters: geoLocation?.accuracy ?? null,
        }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Failed to submit report.')
      }

      setResult({
        success: true,
        message: data.message || 'Your water problem report was submitted successfully.',
        reportId: data.report_id ?? data.id ?? null,
        issueType: issueTypes.find((issue) => issue.value === issueType)?.label || issueType,
        area: area.trim(),
        district,
        state,
        description: description.trim(),
        reporterEmail: reporterEmail.trim(),
        reporterName: reporterName.trim() || 'Anonymous',
        emailSent: data.email_sent === true,
        createdAt: data.created_at ?? null,
        latitude: data.latitude ?? null,
        longitude: data.longitude ?? null,
        locationAccuracyMeters: data.location_accuracy_meters ?? null,
      })

      setIssueType('leaking_tap')
      setState('')
      setDistrict('')
      setArea('')
      setDescription('')
      setReporterName('')
      setReporterEmail('')
      setVerificationCode('')
      setEmailVerificationToken('')
      setVerificationSent(false)
      setGeoLocation(null)
      setLocationMessage('')
      setAiResult(null)
    } catch (err) {
      setError(
        err.message || 'Could not connect to the server. Please check your backend.'
      )
    } finally {
      setLoading(false)
    }
  }

  const markdownContent =
    typeof aiResult === 'string'
      ? aiResult
      : aiResult?.analysis ||
        aiResult?.result ||
        aiResult?.message ||
        (aiResult ? JSON.stringify(aiResult, null, 2) : '')

  const reportCoordinates =
    result?.latitude != null && result?.longitude != null
      ? `${result.latitude.toFixed(6)}, ${result.longitude.toFixed(6)}`
      : null
  const mapUrl = reportCoordinates
    ? `https://www.openstreetmap.org/?mlat=${result.latitude}&mlon=${result.longitude}#map=16/${result.latitude}/${result.longitude}`
    : null

  return (
    <div className="app">
      <Sidebar />

      <main className="main-content">
        <Link to="/" className="back-link">
          Back to dashboard
        </Link>

        <header className="topbar">
          <div>
            <p className="eyebrow">CITIZEN FORM</p>
            <h1>Report a Water Problem</h1>
            <p className="page-subtitle">
              Submit location details and problem description to add your report to Hydroniq.
            </p>
          </div>

          <Link to="/reports" className="btn-secondary">
            View Reports
          </Link>
        </header>

        {result?.success && (
          <section className="receipt-printable" aria-labelledby="receipt-title" role="status">
            <header className="receipt-brand-header">
              <div className="receipt-brand">
                <span className="receipt-brand-mark" aria-hidden="true">H</span>
                <span>
                  <strong>HYDRONIQ</strong>
                  <small>WATER · COMMUNITY · ACTION</small>
                </span>
              </div>
              <span className="receipt-status-badge">Pending review</span>
            </header>

            <div className="receipt-body">
              <p className="eyebrow">WATER REPORT · SUBMISSION RECEIPT</p>
              <h2 id="receipt-title">Your report is on record</h2>
              <p className="receipt-intro">
                Thank you for helping your community protect its water resources.
                Save this receipt to refer to your report later.
              </p>

              <div className="receipt-tracking">
                <span>TRACKING NUMBER</span>
                <strong>#{result.reportId || 'Unavailable'}</strong>
              </div>

              <dl className="receipt-details">
                <div>
                  <dt>Submitted</dt>
                  <dd>{formatReceiptDate(result.createdAt)}</dd>
                </div>
                <div>
                  <dt>Issue type</dt>
                  <dd>{result.issueType}</dd>
                </div>
                <div>
                  <dt>Reported location</dt>
                  <dd>
                    {[result.area, result.district, result.state].filter(Boolean).join(', ')}
                  </dd>
                </div>
                <div>
                  <dt>Reporter</dt>
                  <dd>{result.reporterName}</dd>
                </div>
                <div>
                  <dt>Receipt sent to</dt>
                  <dd>{result.reporterEmail}</dd>
                </div>
                <div>
                  <dt>Current status</dt>
                  <dd>Pending review</dd>
                </div>
              </dl>

              <div className="receipt-description">
                <h3>Problem description</h3>
                <p>{result.description}</p>
              </div>

              {reportCoordinates && (
                <div className="receipt-location">
                  <div>
                    <h3>Device-provided location</h3>
                    <p>{reportCoordinates}</p>
                    {result.locationAccuracyMeters != null && (
                      <small>
                        Approximate accuracy: ±{Math.round(result.locationAccuracyMeters)} m.
                        Device location is not independently verified.
                      </small>
                    )}
                  </div>
                  <a href={mapUrl} target="_blank" rel="noreferrer">
                    View map
                  </a>
                </div>
              )}

              <p className="receipt-email-notice">
                {result.emailSent
                  ? `A detailed receipt has been sent to ${result.reporterEmail}. We will email you when the report status changes.`
                  : `Your report is saved, but we could not email a receipt to ${result.reporterEmail}. Keep your tracking number above.`}
              </p>

              <div className="receipt-actions">
                <button
                  type="button"
                  className="primary-button"
                  onClick={() => window.print()}
                >
                  Print / Save as PDF
                </button>
                <Link to="/reports" className="btn-secondary">View reports</Link>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => setResult(null)}
                >
                  Submit another report
                </button>
                <span>Choose “Save as PDF” in the print dialog to download a PDF copy.</span>
              </div>
            </div>
          </section>
        )}

        {error && (
          <div className="alert-error" role="alert">
            <strong>Action Required</strong>
            <p>{error}</p>
          </div>
        )}

        <section className="report-form-card" hidden={result?.success}>
          <div className="section-heading">
            <div>
              <p className="eyebrow">SECTION 1</p>
              <h2>Problem Details</h2>
            </div>
            <p className="field-help">Fields marked with * are required</p>
          </div>

          <form onSubmit={handleSubmit}>
            <div className="form-grid">
              <div className="form-group">
                <label htmlFor="issueType">Type of water problem *</label>
                <select
                  id="issueType"
                  className="form-input"
                  value={issueType}
                  onChange={(event) => {
                    setIssueType(event.target.value)
                    setAiResult(null)
                    setError('')
                  }}
                  required
                >
                  {issueTypes.map((issue) => (
                    <option key={issue.value} value={issue.value}>
                      {issue.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="state">State / UT *</label>
                <select
                  id="state"
                  className="form-input"
                  value={state}
                  onChange={handleStateChange}
                  required
                >
                  <option value="">Select state / UT</option>
                  {Object.keys(stateDistricts)
                    .sort()
                    .map((stateName) => (
                      <option key={stateName} value={stateName}>
                        {stateName}
                      </option>
                    ))}
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="district">District *</label>
                <select
                  id="district"
                  className="form-input"
                  value={district}
                  onChange={(event) => {
                    setDistrict(event.target.value)
                    setAiResult(null)
                    setError('')
                  }}
                  disabled={!state}
                  required
                >
                  <option value="">
                    {state ? 'Select district' : 'Select state first'}
                  </option>
                  {availableDistricts.map((districtName) => (
                    <option key={districtName} value={districtName}>
                      {districtName}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="area">Area / Locality *</label>
                <input
                  id="area"
                  type="text"
                  className="form-input"
                  placeholder="e.g. Gandhi Maidan, Ward 5"
                  value={area}
                  onChange={(event) => {
                    setArea(event.target.value)
                    setAiResult(null)
                    setError('')
                  }}
                  maxLength={150}
                  required
                />
              </div>

              <div className="form-group form-group-full location-capture">
                <label>Optional device location</label>
                <p className="field-help">
                  Share approximate GPS coordinates to help responders locate the issue.
                  Your browser will ask permission first.
                </p>
                {geoLocation ? (
                  <div className="captured-location">
                    <span>
                      {geoLocation.latitude.toFixed(6)}, {geoLocation.longitude.toFixed(6)}
                      {' '}· ±{Math.round(geoLocation.accuracy)} m
                    </span>
                    <button
                      type="button"
                      className="clear-search-button"
                      onClick={() => {
                        setGeoLocation(null)
                        setLocationMessage('')
                      }}
                    >
                      Remove location
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    className="btn-secondary location-button"
                    onClick={handleGetLocation}
                    disabled={locationLoading || loading}
                  >
                    {locationLoading ? 'Detecting location...' : 'Use my current location'}
                  </button>
                )}
                {locationMessage && (
                  <p className="field-help" role="status">{locationMessage}</p>
                )}
              </div>

              <div className="form-group form-group-full">
                <label htmlFor="description">Describe the problem in detail *</label>
                <textarea
                  id="description"
                  className="form-input"
                  rows={4}
                  placeholder="Explain what happened, nearby landmarks, how long it has been running, and its severity..."
                  value={description}
                  onChange={(event) => {
                    setDescription(event.target.value)
                    setAiResult(null)
                    setError('')
                  }}
                  required
                />
              </div>

              <div className="form-group form-group-full">
                <label htmlFor="reporterName">Your name or organization (optional)</label>
                <input
                  id="reporterName"
                  type="text"
                  className="form-input"
                  placeholder="Enter your name or leave blank to report anonymously"
                  value={reporterName}
                  onChange={(event) => setReporterName(event.target.value)}
                  maxLength={100}
                />
              </div>

              <div className="form-group form-group-full">
                <label htmlFor="reporterEmail">Email for your report receipt *</label>
                <input
                  id="reporterEmail"
                  type="email"
                  className="form-input"
                  placeholder="you@example.com"
                  value={reporterEmail}
                  onChange={(event) => {
                    setReporterEmail(event.target.value)
                    setEmailVerificationToken('')
                    setVerificationSent(false)
                    setVerificationCode('')
                  }}
                  maxLength={254}
                  required
                />
                <div className="email-verification-actions">
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={handleSendVerification}
                    disabled={verificationLoading || loading || Boolean(emailVerificationToken)}
                  >
                    {emailVerificationToken
                      ? 'Email verified'
                      : verificationLoading
                        ? 'Sending...'
                        : 'Send verification code'}
                  </button>
                  {emailVerificationToken && (
                    <span className="verification-confirmed" role="status">
                      This email address is verified.
                    </span>
                  )}
                </div>
                {verificationSent && !emailVerificationToken && (
                  <div className="verification-code-row">
                    <label htmlFor="verificationCode">6-digit code</label>
                    <div className="verification-code-controls">
                      <input
                        id="verificationCode"
                        type="text"
                        className="form-input"
                        inputMode="numeric"
                        autoComplete="one-time-code"
                        pattern="[0-9]{6}"
                        maxLength={6}
                        value={verificationCode}
                        onChange={(event) => setVerificationCode(event.target.value)}
                        aria-label="Email verification code"
                      />
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={handleVerifyEmail}
                        disabled={verificationLoading || verificationCode.length !== 6}
                      >
                        {verificationLoading ? 'Checking...' : 'Verify email'}
                      </button>
                    </div>
                    <p className="field-help">Check your inbox. The code expires in 10 minutes.</p>
                  </div>
                )}
              </div>
            </div>

            <div className="ai-assist-panel">
              <div className="section-heading" style={{ marginBottom: '8px' }}>
                <div>
                  <p className="eyebrow">AUTOMATED ASSISTANT</p>
                  <h3>AI Categorization & Completeness Check</h3>
                </div>
                <span className="ai-badge">Local Processing</span>
              </div>
              <p>
                Run automated analysis to verify classification accuracy and identify any missing details before submission.
              </p>

              <button
                type="button"
                className="btn-secondary"
                onClick={handleAnalyze}
                disabled={aiLoading || loading}
              >
                {aiLoading ? 'Analyzing...' : 'Analyze with AI'}
              </button>
            </div>

            {aiResult && (
              <div className="ai-result-panel">
                <div className="section-heading">
                  <div>
                    <p className="eyebrow">ASSESSMENT RESULT</p>
                    <h2>Pre-Submission Assessment</h2>
                  </div>
                  <span className="ai-badge">Ollama Gemma</span>
                </div>

                <div className="ai-markdown">
                  <ReactMarkdown>{markdownContent}</ReactMarkdown>
                </div>

                <p className="field-help" style={{ marginTop: '12px' }}>
                  AI analysis is an advisory recommendation intended for human review.
                </p>
              </div>
            )}

            <div className="form-actions">
              <button
                type="submit"
                className="primary-button"
                disabled={loading || aiLoading || !emailVerificationToken}
              >
                {loading ? 'Submitting...' : 'Submit Water Problem Report'}
              </button>
            </div>
          </form>
        </section>

        <footer>Hydroniq · Open Infrastructure Platform</footer>
      </main>
    </div>
  )
}

export default ReportPage
