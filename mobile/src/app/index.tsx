import { Redirect } from "expo-router";

import { Loading, Screen } from "@/components/ui";
import { DEMO, LOGIN_ENABLED } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function Gate() {
  const { ready, onboarded, token, server } = useSession();
  if (!ready) return <Screen><Loading /></Screen>;
  if (!DEMO && !server) return <Redirect href="/server" />;     // laptop build: ask for the tunnel address first
  if (!onboarded || (LOGIN_ENABLED && !token)) return <Redirect href="/onboarding" />;   // no registration while login is off
  return <Redirect href="/(tabs)" />;
}
