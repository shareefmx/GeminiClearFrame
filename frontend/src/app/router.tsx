import { createBrowserRouter } from 'react-router-dom';
import { AppLayout } from './layout';
import { AIDetectionPage } from '../pages/AIDetectionPage';
import { BatchProcessingPage } from '../pages/BatchProcessingPage';
import { HelpPage } from '../pages/HelpPage';
import { HistoryPage } from '../pages/HistoryPage';
import { ImageAnalyzerPage } from '../pages/ImageAnalyzerPage';
import { InspectPage } from '../pages/InspectPage';
import { LiveLogsPage } from '../pages/LiveLogsPage';
import { MetadataInspectorPage } from '../pages/MetadataInspectorPage';
import { OverviewPage } from '../pages/OverviewPage';
import { PrivacyCleanupPage } from '../pages/PrivacyCleanupPage';
import { RepoNotesPage } from '../pages/RepoNotesPage';
import { SettingsPage } from '../pages/SettingsPage';
import { VideoAnalyzerPage } from '../pages/VideoAnalyzerPage';

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <OverviewPage /> },
      { path: 'image-analyzer', element: <ImageAnalyzerPage /> },
      { path: 'video-analyzer', element: <VideoAnalyzerPage /> },
      { path: 'ai-detection', element: <AIDetectionPage /> },
      { path: 'metadata', element: <MetadataInspectorPage /> },
      { path: 'privacy-cleanup', element: <PrivacyCleanupPage /> },
      { path: 'batch', element: <BatchProcessingPage /> },
      { path: 'history', element: <HistoryPage /> },
      { path: 'logs', element: <LiveLogsPage /> },
      { path: 'inspect', element: <InspectPage /> },
      { path: 'repo-notes', element: <RepoNotesPage /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: 'help', element: <HelpPage /> },
    ],
  },
]);
