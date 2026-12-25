import { Redirect } from "expo-router";

// Unknown paths (old links, or a host serving the web build under another path) go back to the start.
export default function NotFound() {
  return <Redirect href="/" />;
}
