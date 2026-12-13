import { redirect } from "next/navigation";

// The app opens straight on the family dashboard; "Home" in the sidebar explains what Anvaya is.
export default function Root() {
  redirect("/dashboard");
}
