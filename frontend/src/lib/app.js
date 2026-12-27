import { createContext, useContext } from "react";

// What every screen shares: the API, the sign-in, the chat store, the map and settings.
export const AppContext = createContext(null);
export const useApp = () => useContext(AppContext);
