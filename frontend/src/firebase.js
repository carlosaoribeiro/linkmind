import { initializeApp } from 'firebase/app';
import { getAuth, GoogleAuthProvider, signInWithPopup, signOut } from 'firebase/auth';

const firebaseConfig = {
  apiKey: "AIzaSyDhWIWhDcO4XlKZ1lpV4wsOWCp6arAEB51c",
  authDomain: "linkmind-a550e.firebaseapp.com",
  projectId: "linkmind-a550e",
  storageBucket: "linkmind-a550e.firebasestorage.app",
  messagingSenderId: "1029287585366",
  appId: "1:1029287585366:web:9f904ca9efda55d8377df7",
  measurementId: "G-XDXL47V4E2"
};

const app = initializeApp(firebaseConfig);
export const auth = getAuth(app);
export const googleProvider = new GoogleAuthProvider();

export const signInWithGoogle = async () => {
  try {
    const result = await signInWithPopup(auth, googleProvider);
    return result.user;
  } catch (error) {
    console.error('Error signing in with Google:', error);
    throw error;
  }
};

export const logOut = async () => {
  try {
    await signOut(auth);
  } catch (error) {
    console.error('Error signing out:', error);
    throw error;
  }
};

export default app;