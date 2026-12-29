import { createBrowserRouter } from 'react-router-dom';
import { AppLayout } from './layout';
import { OverviewPage } from '../pages/OverviewPage';
import { InspectPage } from '../pages/InspectPage';
import { HistoryPage } from '../pages/HistoryPage';
import { RepoNotesPage } from '../pages/RepoNotesPage';
import { SettingsPage } from '../pages/SettingsPage';
import { HelpPage } from '../pages/HelpPage';

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <OverviewPage /> },
      { path: 'inspect', element: <InspectPage /> },
      { path: 'history', element: <HistoryPage /> },
      { path: 'repo-notes', element: <RepoNotesPage /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: 'help', element: <HelpPage /> },
    ],
  },
]);
