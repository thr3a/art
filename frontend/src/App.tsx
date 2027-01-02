import '@mantine/core/styles.css';
import { MantineProvider } from '@mantine/core';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import About from './pages/About';
import Artwork from './pages/Artwork';
import Home from './pages/Home';
import ListDetail from './pages/ListDetail';
import Lists from './pages/Lists';
import NotFound from './pages/NotFound';
import Reels from './pages/Reels';
import { theme } from './theme';

export default function App() {
  return (
    <MantineProvider theme={theme}>
      <BrowserRouter>
        <Routes>
          <Route path='/' element={<Home />} />
          <Route path='/artworks/:id' element={<Artwork />} />
          <Route path='/lists' element={<Lists />} />
          <Route path='/lists/:id' element={<ListDetail />} />
          <Route path='/reels' element={<Reels />} />
          <Route path='/about' element={<About />} />
          <Route path='*' element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </MantineProvider>
  );
}
