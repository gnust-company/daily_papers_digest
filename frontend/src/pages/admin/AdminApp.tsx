import { Route, Routes } from 'react-router-dom';
import AdminLayout from './AdminLayout';
import Jobs from './Jobs';
import Overview from './Overview';
import Settings from './Settings';
import TagsAdmin from './Tags';
import Workers from './Workers';

/** Admin section, mounted at /admin/*. Loaded lazily and left out of the GitHub Pages build. */
export default function AdminApp() {
  return (
    <Routes>
      <Route element={<AdminLayout />}>
        <Route index element={<Overview />} />
        <Route path="jobs" element={<Jobs />} />
        <Route path="workers" element={<Workers />} />
        <Route path="tags" element={<TagsAdmin />} />
        <Route path="settings" element={<Settings />} />
      </Route>
    </Routes>
  );
}
