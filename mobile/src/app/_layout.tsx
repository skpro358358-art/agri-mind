import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { SessionProvider } from "@/lib/session";

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <SessionProvider>
        <StatusBar style="dark" />
        <Stack screenOptions={{ headerShown: false }}>
          <Stack.Screen name="index" />
          <Stack.Screen name="server" />
          <Stack.Screen name="profile" />
          <Stack.Screen name="password" />
          <Stack.Screen name="onboarding" />
          <Stack.Screen name="login" />
          <Stack.Screen name="(tabs)" />
          <Stack.Screen name="market/[id]" options={{ headerShown: true, title: "" }} />
          <Stack.Screen name="exports/[iso3]" options={{ headerShown: true, title: "" }} />
          <Stack.Screen name="accuracy" options={{ headerShown: true, title: "" }} />
        </Stack>
      </SessionProvider>
    </SafeAreaProvider>
  );
}
