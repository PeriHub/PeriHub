/** What the desktop app hands to this page (PeriHub/desktop, src/preload.js). Undefined in a browser. */
interface DesktopBridge {
  dataFolder(): Promise<string>;
  /** Asks for a folder, then restarts the app with it. */
  changeDataFolder(): Promise<void>;
  version(): Promise<string>;
  /** The app shows the result and asks before it downloads or restarts. */
  checkForUpdates(): Promise<void>;
}

export const desktopBridge = () => (window as { periHubDesktop?: DesktopBridge }).periHubDesktop;
