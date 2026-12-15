-- What a page needs to show an illustration honestly: a description for people who can't see it,
-- and a link to the licence. The table is still empty, so the columns can be required at once.
ALTER TABLE illustration
    ADD COLUMN description text NOT NULL,   -- also says where a photo was taken
    ADD COLUMN license_url text,
    -- Creative Commons licences require credit and a link. Public-domain works need neither.
    ADD CONSTRAINT cc_needs_credit CHECK (
        license NOT LIKE 'CC BY%' OR (creator IS NOT NULL AND license_url IS NOT NULL)
    );
