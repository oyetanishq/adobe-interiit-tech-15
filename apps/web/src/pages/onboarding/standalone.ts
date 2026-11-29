import { createContext, type ReactNode } from "react";

/**
 * Set when onboarding's screens are shown outside onboarding (pages/skill-check): what replaces "Save and exit"
 * in the frame. Null inside onboarding.
 */
export const StandaloneExit = createContext<ReactNode | null>(null);
