import { Brain } from 'lucide-react';
import { Button } from '@/components/ui/button';

const Landing = ({ onSignIn, onGuestMode }) => {
  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-50 via-white to-gray-100">
      <div className="container mx-auto px-4 py-16 flex flex-col items-center justify-center min-h-screen">
        <div className="max-w-2xl w-full text-center space-y-12">
          {/* Logo & Branding */}
          <div className="space-y-4">
            <div className="flex items-center justify-center gap-3">
              <div className="p-3 bg-gray-900 rounded-2xl">
                <Brain className="w-8 h-8 text-white" />
              </div>
            </div>
            <h1
              data-testid="landing-title"
              className="text-5xl sm:text-6xl lg:text-7xl font-bold text-gray-900"
              style={{ fontFamily: 'Manrope, sans-serif' }}
            >
              LinkMind
            </h1>
            <p
              className="text-lg text-gray-600 max-w-xl mx-auto"
              style={{ fontFamily: 'Inter, sans-serif' }}
            >
              The mind that understands your links. Transform saved Instagram
              videos into searchable, organized knowledge.
            </p>
          </div>

          {/* Value Props */}
          <div className="grid gap-4 text-left max-w-lg mx-auto">
            <div className="p-4 bg-white rounded-xl border border-gray-200">
              <h3 className="font-semibold text-gray-900 mb-1">AI-Powered Analysis</h3>
              <p className="text-sm text-gray-600">
                Automatically extracts topics, sources, and key insights from your
                saved videos
              </p>
            </div>
            <div className="p-4 bg-white rounded-xl border border-gray-200">
              <h3 className="font-semibold text-gray-900 mb-1">
                Full Transcription
              </h3>
              <p className="text-sm text-gray-600">
                Complete text transcription for easy searching and reference
              </p>
            </div>
            <div className="p-4 bg-white rounded-xl border border-gray-200">
              <h3 className="font-semibold text-gray-900 mb-1">
                Organized Library
              </h3>
              <p className="text-sm text-gray-600">
                Never lose track of valuable content again with smart categorization
              </p>
            </div>
          </div>

          {/* CTA Buttons */}
          <div className="flex flex-col gap-3 max-w-sm mx-auto">
            <Button
              data-testid="google-signin-btn"
              onClick={onSignIn}
              size="lg"
              className="w-full bg-gray-900 hover:bg-gray-800 text-white font-medium py-6 rounded-xl transition-colors"
            >
              Sign in with Google
            </Button>
            <Button
              data-testid="guest-mode-btn"
              onClick={onGuestMode}
              variant="outline"
              size="lg"
              className="w-full border-gray-300 hover:bg-gray-50 text-gray-700 font-medium py-6 rounded-xl transition-colors"
            >
              Continue as Guest
            </Button>
          </div>

          {/* Footer Note */}
          <p className="text-xs text-gray-500 mt-8">
            Guest mode saves data locally. Sign in to sync across devices.
          </p>
        </div>
      </div>
    </div>
  );
};

export default Landing;