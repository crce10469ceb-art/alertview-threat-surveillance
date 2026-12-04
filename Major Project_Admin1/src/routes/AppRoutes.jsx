import { Navigate, Route, Routes } from 'react-router-dom'
import AppLayout from '@/layouts/AppLayout'
import ComingSoon from '@/screens/ComingSoon'
import Overview from '@/screens/Overview'
import ZoneDetail from '@/screens/ZoneDetail'
import ZonesRedirect from '@/screens/ZoneDetail/ZonesRedirect'
import LiveAlerts from '@/screens/LiveAlerts'
import Review from '@/screens/Review'
import Prediction from '@/screens/Prediction'
import Feedback from '@/screens/Feedback'

export default function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Overview />} />
        <Route path="zones" element={<ZonesRedirect />} />
        <Route path="zones/:zoneId" element={<ZoneDetail />} />
        <Route path="alerts" element={<LiveAlerts />} />
        <Route path="review" element={<Review />} />
        <Route path="review/:caseId" element={<Review />} />
        <Route path="watchlist" element={<Navigate to="/" replace />} />
        <Route path="prediction" element={<Prediction />} />
        <Route path="feedback" element={<Feedback />} />
        <Route path="*" element={<ComingSoon />} />
      </Route>
    </Routes>
  )
}
