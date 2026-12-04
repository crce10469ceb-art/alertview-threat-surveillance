import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import CaseCard from './CaseCard'
import ReviewHeader from './ReviewHeader'
import { DEFAULT_CASE_ID, getReviewCase } from '@/data/reviewCases'
import useElapsedSeconds from '@/hooks/useElapsedSeconds'
import { apiUrl, backendAssetUrl } from '@/config/api'
import { formatIST, nowIST } from '@/utils/time'

const REVIEW_CURSOR_KEY = 'alertview.review.nextCaseId'

export default function Review() {
  const { caseId } = useParams()
  const navigate = useNavigate()
  const isSavedCase = /^\d+$/.test(caseId || '')
  const [loadedCase, setLoadedCase] = useState(null)
  const [pendingAlerts, setPendingAlerts] = useState([])
  const [saveError, setSaveError] = useState('')
  const [isLoadingCase, setIsLoadingCase] = useState(true)
  const reviewCase = loadedCase || (caseId ? getReviewCase(caseId) : null)
  const receivedSeconds = useElapsedSeconds(reviewCase?.receivedSecondsAgo ?? 0)
  const [decision, setDecision] = useState(null)
  const [decisionTime, setDecisionTime] = useState('')

  useEffect(() => {
    let cancelled = false
    fetch(apiUrl('/alerts?status=pending&limit=500'))
      .then((response) => {
        if (!response.ok) throw new Error(`Pending alerts request failed: ${response.status}`)
        return response.json()
      })
      .then((alerts) => {
        if (!cancelled) {
          const orderedAlerts = [...alerts].sort((left, right) => left.id - right.id)
          setPendingAlerts(orderedAlerts)
          if (!isSavedCase) {
            const savedNextId = window.localStorage.getItem(REVIEW_CURSOR_KEY)
            const savedNextAlert = orderedAlerts.find((alert) => String(alert.id) === savedNextId)
            const nextAlert = savedNextAlert || orderedAlerts[0]
            if (nextAlert) {
              navigate(`/review/${nextAlert.id}`, { replace: true })
            } else {
              window.localStorage.removeItem(REVIEW_CURSOR_KEY)
            }
          }
          if (!isSavedCase) setIsLoadingCase(false)
        }
      })
      .catch((error) => {
        console.error('[Review] Could not load pending alerts:', error)
        if (!cancelled) {
          setSaveError('Could not load pending alerts.')
          setIsLoadingCase(false)
        }
      })
    return () => { cancelled = true }
  }, [isSavedCase, navigate])

  useEffect(() => {
    if (!isSavedCase) return undefined
    let cancelled = false
    setLoadedCase(null)
    setDecision(null)
    setDecisionTime('')
    setIsLoadingCase(true)
    fetch(apiUrl(`/alerts/review-case/${caseId}`))
      .then((response) => {
        if (!response.ok) throw new Error(`Review case request failed: ${response.status}`)
        return response.json()
      })
      .then((data) => {
        if (!cancelled) {
          setLoadedCase({
            ...data,
            liveCapture: { ...data.liveCapture, src: backendAssetUrl(data.liveCapture?.src) },
          })
          setIsLoadingCase(false)
        }
      })
      .catch((error) => {
        console.error('[Review] Could not load alert:', error)
        if (!cancelled) {
          setSaveError('Could not load this saved alert.')
          setIsLoadingCase(false)
        }
      })
    return () => { cancelled = true }
  }, [caseId, isSavedCase])

  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') navigate('/alerts')
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [navigate])

  if (isLoadingCase) {
    return <div className="px-6 py-8"><p className="font-mono text-caption text-muted">Loading saved alert...</p></div>
  }

  if (!reviewCase && !isSavedCase) {
    return (
      <div className="px-6 py-8">
        <h1 className="text-h1 font-semibold text-white">Review queue is clear</h1>
        <Link to="/alerts" className="mt-3 inline-block font-mono text-body text-ok hover:underline">BACK TO LIVE ALERTS</Link>
      </div>
    )
  }

  if (!reviewCase) {
    return (
      <div className="px-6 py-8">
        <h1 className="text-h1 font-semibold text-white">Case not found</h1>
        <Link to="/alerts" className="mt-3 inline-block font-mono text-body text-ok hover:underline">BACK TO LIVE ALERTS</Link>
      </div>
    )
  }

  const alertType = reviewCase.alertType || 'Face Match'
  const details = (reviewCase.details || [])
    .filter((detail) => alertType !== 'Face Match' || detail.label !== 'Concurrent signals')
    .map((detail) => detail.label === 'Timestamp'
      ? {
          ...detail,
          value: `${formatIST(detail.value, { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', second: undefined })} IST`,
        }
      : detail)
  const currentTime = () => `${formatIST(nowIST(), { day: undefined, month: undefined })} IST`

  const handleDecision = async (nextDecision) => {
    setSaveError('')
    if (isSavedCase) {
      try {
        const response = await fetch(apiUrl(`/alerts/${caseId}/review`), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ confirmed: nextDecision === 'confirmed', notes: null }),
        })
        if (!response.ok) throw new Error(`Review save failed: ${response.status}`)
        const currentIndex = pendingAlerts.findIndex((alert) => String(alert.id) === String(caseId))
        const nextAlert = currentIndex >= 0
          ? pendingAlerts[currentIndex + 1]
          : pendingAlerts.find((alert) => alert.id > Number(caseId)) || pendingAlerts[0]
        if (nextAlert) {
          window.localStorage.setItem(REVIEW_CURSOR_KEY, String(nextAlert.id))
          navigate(`/review/${nextAlert.id}`)
        } else {
          window.localStorage.removeItem(REVIEW_CURSOR_KEY)
          navigate('/alerts')
        }
        return
      } catch (error) {
        console.error('[Review] Could not save decision:', error)
        setSaveError('Decision could not be saved to the backend.')
        return
      }
    }
    setDecision(nextDecision)
    setDecisionTime(currentTime())
  }

  return (
    <div className="mx-auto max-w-[808px] px-6 pt-10 pb-6">
      <ReviewHeader caseId={reviewCase.id} alertType={alertType} />
      <div className="mt-4">
        <CaseCard
          reviewCase={{ ...reviewCase, alertType, details }}
          receivedSeconds={receivedSeconds}
          decision={decision}
          decisionTime={decisionTime}
          onDecision={handleDecision}
          onUndo={() => setDecision(null)}
        />
      </div>
      {saveError && <p role="alert" className="mt-2 text-center text-caption text-danger">{saveError}</p>}
      <p className="mt-3 text-center font-mono text-micro tracking-wide font-medium text-muted uppercase">Esc to return · Your decision is added to the audit log.</p>
    </div>
  )
}