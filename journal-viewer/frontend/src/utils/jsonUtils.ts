// Utility function to clean up escaped newlines in JSON for better human readability
export const cleanupJsonForDisplay = (obj: any): any => {
  if (typeof obj === 'string') {
    // Check if the string looks like JSON and try to parse it
    if (obj.trim().startsWith('{') || obj.trim().startsWith('[')) {
      try {
        const parsed = JSON.parse(obj);
        return cleanupJsonForDisplay(parsed);
      } catch (e) {
        // If parsing fails, just clean up the string
        return obj.replace(/\\\\n/g, '\n').replace(/\\n/g, '\n');
      }
    }
    // Convert escaped newlines to actual newlines for better readability
    // Handle both double-escaped (\\n) and single-escaped (\n) newlines
    return obj.replace(/\\\\n/g, '\n').replace(/\\n/g, '\n');
  } else if (Array.isArray(obj)) {
    return obj.map(cleanupJsonForDisplay);
  } else if (obj && typeof obj === 'object') {
    const cleaned: any = {};
    for (const [key, value] of Object.entries(obj)) {
      cleaned[key] = cleanupJsonForDisplay(value);
    }
    return cleaned;
  }
  return obj;
};
