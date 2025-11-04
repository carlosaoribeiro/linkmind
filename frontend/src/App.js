import { useState, useEffect } from 'react';
import '@/App.css';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import axios from 'axios';
import { auth, signInWithGoogle, logOut } from './firebase';
import { onAuthStateChanged } from 'firebase/auth';
import Landing from './pages/Landing';
import Dashboard from './pages/Dashboard';
import { Toaster } from '@/components/ui/sonner';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

export const api = axios.create({
  baseURL: API,
});

function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [guestMode, setGuestMode] = useState(false);

  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, (currentUser) => {
      setUser(currentUser);
      setLoading(false);
    });

    return () => unsubscribe();
  }, []);

  const handleGoogleSignIn = async () => {
    try {
      await signInWithGoogle();
    } catch (error) {
      console.error('Sign in failed:', error);
      // Check if it's a popup blocked error
      if (error.code === 'auth/popup-blocked' || error.code === 'auth/cancelled-popup-request') {
        alert('Please allow popups for this site to sign in with Google');
      } else {
        alert('Sign in failed. Please try again or use Guest mode.');
      }
    }
  };

  const handleLogout = async () => {
    try {
      await logOut();
      setGuestMode(false);
    } catch (error) {
      console.error('Logout failed:', error);
    }
  };

  const handleGuestMode = () => {
    setGuestMode(true);
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="text-gray-600">Loading...</div>
      </div>
    );
  }

  return (
    <div className="App">
      <Toaster position="top-center" richColors />
      <BrowserRouter>
        <Routes>
          <Route
            path="/"
            element={
              user || guestMode ? (
                <Navigate to="/dashboard" replace />
              ) : (
                <Landing
                  onSignIn={handleGoogleSignIn}
                  onGuestMode={handleGuestMode}
                />
              )
            }
          />
          <Route
            path="/dashboard"
            element={
              user || guestMode ? (
                <Dashboard
                  user={user}
                  isGuest={guestMode}
                  onLogout={handleLogout}
                />
              ) : (
                <Navigate to="/" replace />
              )
            }
          />
        </Routes>
      </BrowserRouter>
    </div>
  );
}

export default App;