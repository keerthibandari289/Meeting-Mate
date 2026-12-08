import { Component } from 'react'
import { AlertCircle, RefreshCw } from 'lucide-react'
import { Button } from '../components/common/Button'
import { translateRuntime } from '../i18n'

export class RouteErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, errorMessage: '' }
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || translateRuntime('routes.errorFallback'),
    }
  }

  handleRetry = () => {
    this.setState({ hasError: false, errorMessage: '' })
  }

  handleReload = () => {
    window.location.reload()
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-[60vh] items-center justify-center bg-[#060918] p-6">
          <div className="mm-scale-in mm-glass-card w-full max-w-md rounded-2xl border border-rose-400/25 p-6 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-rose-400/30 bg-rose-500/15 text-rose-300">
              <AlertCircle className="h-6 w-6" aria-hidden="true" />
            </div>
            <h2 className="mt-4 font-display text-base font-semibold text-white">
              {translateRuntime('routes.errorTitle')}
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
              {this.state.errorMessage}
            </p>
            <div className="mt-5 flex items-center justify-center gap-2.5">
              <Button type="button" variant="secondary" size="sm" onClick={this.handleRetry}>
                {translateRuntime('routes.tryAgain')}
              </Button>
              <Button type="button" size="sm" onClick={this.handleReload}>
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                {translateRuntime('routes.reloadApp')}
              </Button>
            </div>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}
