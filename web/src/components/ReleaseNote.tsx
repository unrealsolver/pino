import { Anchor, Badge, Group, Paper, Stack, Text, Title } from "@mantine/core";

import type { ChangelogRelease } from "../changelog";

const categoryColors = {
  Feature: "amber",
  Fix: "blue",
  Maintenance: "gray"
};

const releaseDateFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC"
});

export function ReleaseNote({ release }: { release: ChangelogRelease }) {
  const { version, date, url, entries } = release;

  return (
    <Paper component="section" withBorder p="lg">
      <Stack gap="md">
        <Group gap="sm" align="baseline">
          <Title order={2} size="h3">
            {url ? <Anchor href={url} inherit>{version}</Anchor> : version}
          </Title>
          {date && (
            <Text component="time" dateTime={date} size="sm" c="dimmed">
              {releaseDateFormat.format(new Date(date))}
            </Text>
          )}
        </Group>
        <Stack component="ul" gap="sm" m={0} p={0}>
          {entries.map(({ category, description }) => (
            <Group key={description} component="li" gap="xs">
              <Badge color={categoryColors[category]} variant="light" tt="none">
                {category}
              </Badge>
              <Text size="sm">{description}</Text>
            </Group>
          ))}
        </Stack>
      </Stack>
    </Paper>
  );
}
