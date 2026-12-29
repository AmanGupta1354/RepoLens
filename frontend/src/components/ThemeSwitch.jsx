// The glass switch for the colour theme: sun, eclipse or moon. For keyboards and screen readers these are three
// ordinary radio buttons. The track and the glass are only a picture of which one is chosen.
import { chooseTheme, THEMES, useTheme } from '../theme.js'
import '../styles/theme-switch.css'

const NAMES = { light: 'Light', eclipse: 'Eclipse', dark: 'Dark' }
const RAYS = [0, 45, 90, 135, 180, 225, 270, 315]

export default function ThemeSwitch() {
  const theme = useTheme()
  return (
    <fieldset className="theme-switch" style={{ '--at': THEMES.indexOf(theme) }}>
      <legend className="sr-only">Color theme</legend>
      <span className="switch-track" aria-hidden="true">
        <span className={theme === 'dark' ? 'switch-name' : 'switch-name switch-gone'}>Dark</span>
        <span className={theme === 'light' ? 'switch-name' : 'switch-name switch-gone'}>Light</span>
      </span>
      <span className="switch-glass" aria-hidden="true">
        <i className={theme === 'light' ? 'switch-bend switch-gone' : 'switch-bend'} />
        <i className={theme === 'dark' ? 'switch-bend switch-bend-right switch-gone' : 'switch-bend switch-bend-right'} />
        <svg viewBox="0 0 24 24" className={theme === 'light' ? 'switch-sun' : 'switch-sun switch-gone'}>
          <circle cx="12" cy="12" r="5" />
          {RAYS.map((angle) => (
            <path key={angle} d="M12 2.2v2" transform={`rotate(${angle} 12 12)`} />
          ))}
        </svg>
        <span className={theme === 'eclipse' ? 'switch-eclipse' : 'switch-eclipse switch-gone'} />
        <svg viewBox="0 0 24 24" className={theme === 'dark' ? 'switch-moon' : 'switch-moon switch-gone'}>
          <path d="M9.6 3.2a9 9 0 1 0 11.2 11.2A8.2 8.2 0 0 1 9.6 3.2Z" />
        </svg>
      </span>
      {THEMES.map((name) => (
        <label key={name} title={NAMES[name]}>
          <input
            type="radio"
            name="theme"
            value={name}
            checked={theme === name}
            onChange={() => chooseTheme(name)}
            className="sr-only"
          />
          <span className="sr-only">{NAMES[name]}</span>
        </label>
      ))}
    </fieldset>
  )
}
