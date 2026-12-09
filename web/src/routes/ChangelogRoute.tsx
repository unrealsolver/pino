import { Anchor, Container, Group, Stack, Title } from "@mantine/core";
import { Link } from "react-router-dom";

import { changelog } from "../changelog";
import { ReleaseNote } from "../components/ReleaseNote";

export function ChangelogRoute() {
  return (
    <Container component="main" size="md" px="md" py="xl">
      <Stack>
        <Group justify="space-between" align="baseline">
          <Title order={1}>Changelog</Title>
          <Anchor component={Link} to="/status" size="sm">
            Data status
          </Anchor>
        </Group>
        {changelog.map((release) => (
          <ReleaseNote key={release.version} release={release} />
        ))}
      </Stack>
    </Container>
  );
}
